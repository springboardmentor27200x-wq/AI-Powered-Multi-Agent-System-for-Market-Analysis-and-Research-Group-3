import hashlib
import datetime
import re
import urllib.parse
from typing import List, Dict, Any, Optional
import feedparser
from dateutil import parser as date_parser
import yfinance as yf
from threading import Lock
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.services.provider_governance import record_provider_event


SOCIAL_MEDIA_PUBLISHERS = {"facebook", "twitter", "x.com", "instagram", "reddit"}


def classify_publisher(publisher: Optional[str]) -> str:
    """Classifies a news publisher string into a verified editorial or channel category."""
    pub_lower = (publisher or "").strip().lower()
    if any(s in pub_lower for s in SOCIAL_MEDIA_PUBLISHERS):
        return "SOCIAL_MEDIA"
    if any(w in pub_lower for w in ["bse", "nse", "exchange", "announcement"]):
        return "CORPORATE_ANNOUNCEMENT"
    if any(w in pub_lower for w in ["sebi", "rbi", "mca", "tribunal"]):
        return "REGULATORY_DISCLOSURE"
    if any(
        w in pub_lower
        for w in [
            "reuters",
            "bloomberg",
            "economic times",
            "economictimes",
            "livemint",
            "mint",
            "business standard",
            "moneycontrol",
            "financial express",
            "cnbc",
            "ndtv",
            "hindu",
            "financial times",
        ]
    ):
        return "FINANCIAL_JOURNALISM"
    return "MARKET_COMMENTARY"


class NewsCollector:
    """
    Dedicated Financial News Collector.
    Collects company-specific news using free RSS feeds (Google News India Financials)
    and Yahoo Finance news.
    Features:
      - Relevance filtering (discards unrelated broad market noise)
      - Date sanity validation (filters out invalid/future dates)
      - Publisher attribution (distinguishes primary publishers from aggregators)
      - Deduplication using canonical URLs and SHA-256 content hashes
      - Excerpt preservation (does not claim full text was analyzed)
    """

    KNOWN_PUBLISHERS = {
        "economictimes.indiatimes.com": "The Economic Times",
        "livemint.com": "Mint",
        "business-standard.com": "Business Standard",
        "moneycontrol.com": "Moneycontrol",
        "reuters.com": "Reuters",
        "bloomberg.com": "Bloomberg",
        "cnbctv18.com": "CNBC-TV18",
        "financialexpress.com": "The Financial Express",
        "thehindubusinessline.com": "The Hindu Business Line",
        "ndtvprofit.com": "NDTV Profit",
        "zeebiz.com": "Zee Business"
    }

    def __init__(self):
        self._ingest_locks_guard = Lock()
        self._ingest_locks: Dict[int, Lock] = {}

    def _get_ingest_lock(self, stock_id: int) -> Lock:
        with self._ingest_locks_guard:
            if stock_id not in self._ingest_locks:
                self._ingest_locks[stock_id] = Lock()
            return self._ingest_locks[stock_id]

    @staticmethod
    def normalize_headline(title: Optional[str]) -> str:
        """Normalizes a headline by lowercasing and stripping punctuation and extra whitespace."""
        return " ".join(re.sub(r"[^\w\s]", "", (title or "").lower()).split())

    @staticmethod
    def normalize_url(raw_url: Optional[str]) -> str:
        """Normalizes an article URL by removing tracking parameters, fragments, and trailing slashes."""
        if not raw_url or not raw_url.strip():
            return ""
        try:
            parsed = urllib.parse.urlsplit(raw_url.strip())
            scheme = (parsed.scheme or "https").lower()
            netloc = parsed.netloc.lower()
            path = parsed.path.rstrip("/") or "/"
            query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
            filtered_pairs = [
                (k, v)
                for k, v in query_pairs
                if k.lower() not in {"oc", "fbclid", "gclid", "mc_cid", "mc_eid"}
                and not k.lower().startswith("utm_")
            ]
            clean_query = urllib.parse.urlencode(sorted(filtered_pairs))
            return urllib.parse.urlunsplit((scheme, netloc, path, clean_query, ""))
        except Exception:
            return raw_url.strip()

    @staticmethod
    def _utc_date_key(published_at: Optional[datetime.datetime]) -> str:
        if not published_at:
            return "nodate"
        if published_at.tzinfo is not None:
            return published_at.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d")
        return published_at.strftime("%Y-%m-%d")

    @staticmethod
    def _ensure_utc(dt: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
        if dt is None:
            return None
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=datetime.timezone.utc)

    @staticmethod
    def generate_story_fingerprint(
        title: str,
        published_at: Optional[datetime.datetime],
        fallback_dt: Optional[datetime.datetime] = None,
    ) -> str:
        """
        Generates a stable story fingerprint excluding mutable publisher labels.
        When `published_at` is missing, falls back to `fallback_dt` UTC date (`undated:YYYY-MM-DD`)
        so repeated undated generic headlines across different quarters remain distinct.
        """
        if published_at is not None:
            date_str = NewsCollector._utc_date_key(published_at)
        elif fallback_dt is not None:
            date_str = f"undated:{NewsCollector._utc_date_key(fallback_dt)}"
        else:
            date_str = "nodate"
        norm_title = NewsCollector.normalize_headline(title)
        data = f"{norm_title}|{date_str}"
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    @staticmethod
    def is_duplicate_story(
        seen_urls: set,
        seen_titles: Dict[str, List[tuple]],
        canonical_url: Optional[str],
        url: Optional[str],
        headline: Optional[str],
        published_at: Optional[datetime.datetime],
        retrieved_at: Optional[datetime.datetime] = None,
        window_days: int = 7,
    ) -> bool:
        """
        Conservative deduplication check:
          1. Identical normalized canonical URL always collapses (even if publisher or headline changed).
          2. Identical normalized headline merges ONLY within `window_days` of another occurrence
             with matching date provenance (both dated within 7d, or both undated retrieved within 7d).
             Identical generic headlines published in different quarters (> 7d apart) are preserved distinct.
        """
        norm_url = NewsCollector.normalize_url(canonical_url or url)
        norm_title = NewsCollector.normalize_headline(headline)

        if norm_url and norm_url in seen_urls:
            return True

        pub_utc = NewsCollector._ensure_utc(published_at)
        ret_utc = NewsCollector._ensure_utc(retrieved_at)
        max_delta = window_days * 86400

        if norm_title:
            for prev_pub, prev_ret in seen_titles.get(norm_title, []):
                if pub_utc is not None and prev_pub is not None:
                    if abs((prev_pub - pub_utc).total_seconds()) <= max_delta:
                        return True
                elif pub_utc is None and prev_pub is None:
                    if ret_utc is None or prev_ret is None:
                        return True
                    if abs((prev_ret - ret_utc).total_seconds()) <= max_delta:
                        return True

        if norm_url:
            seen_urls.add(norm_url)
        if norm_title:
            seen_titles.setdefault(norm_title, []).append((pub_utc, ret_utc))
        return False

    @staticmethod
    def generate_content_hash(
        title: str,
        publisher: str = "",
        published_at: Optional[datetime.datetime] = None,
    ) -> str:
        """Generates primary deduplication hash independent of mutable publisher names."""
        return NewsCollector.generate_story_fingerprint(title, published_at)

    AMBIGUOUS_ROOTS = {
        "tata", "adani", "birla", "bajaj", "mahindra", "reliance",
        "hinduja", "godrej", "hdfc", "icici", "axis", "kotak", "state", "indian", "bank",
    }

    UNRELATED_SUBSIDIARY_EXCLUSIONS = {
        "RELIANCE": ("reliance power", "reliance infrastructure", "reliance capital", "reliance communications", "reliance naval", "reliance home finance"),
        "TCS": ("tata motors", "tata steel", "tata power", "tata chemicals", "tata consumer", "tata elxsi", "tata communications"),
    }

    QUOTE_STUB_PATTERNS = (
        "stock historical prices and data",
        "stock price, news, quote and history",
        "stock price, news, quote & history",
        "share price today, stock price",
    )

    @staticmethod
    def is_quote_stub_article(headline: Optional[str], url: Optional[str] = None) -> bool:
        """Detects directory/quote-lookup stub pages that are not genuine news articles."""
        h_lower = (headline or "").strip().lower()
        u_lower = (url or "").strip().lower()
        if any(pat in h_lower for pat in NewsCollector.QUOTE_STUB_PATTERNS):
            return True
        if "finance.yahoo.com/quote/" in u_lower and ("/history" in u_lower or u_lower.rstrip("/").endswith((".ns", ".bo"))):
            return True
        return False

    @staticmethod
    def is_relevant_article(text: Optional[str], stock: Any) -> bool:
        """
        Verifies genuine company association using word-boundary ticker, company phrase,
        and curated alias matching while preventing conglomerate-root false positives.
        """
        if not text:
            return False
        text_lower = " ".join(text.lower().split())
        ticker_upper = (getattr(stock, "ticker", "") or "").upper()
        ticker_lower = ticker_upper.lower()
        stock_name = getattr(stock, "name", "") or ""

        # 1. Clean company phrase without legal suffix (e.g. "Reliance Industries", "Tata Consultancy Services")
        clean_full = re.sub(r"\b(limited|ltd|plc|inc|corp|corporation)\b\.?", "", stock_name.lower()).strip()
        clean_full = " ".join(clean_full.split())
        if len(clean_full) >= 4 and re.search(rf"\b{re.escape(clean_full)}\b", text_lower):
            return True

        # 2. Reject explicit sibling-company mentions (e.g. Reliance Power for RELIANCE, Tata Motors for TCS)
        #    unless an unambiguous target alias/ticker tag also appears
        has_target_alias = any(
            re.search(rf"\b{re.escape(al)}\b", text_lower)
            for al in ({"RELIANCE": ["ril", "jio platforms", "reliance retail", "reliance jio", "reliance.ns"], "TCS": ["tcs", "tata consultancy", "tcs.ns"]}.get(ticker_upper, []))
        )
        if not has_target_alias:
            for excl in NewsCollector.UNRELATED_SUBSIDIARY_EXCLUSIONS.get(ticker_upper, ()):
                if excl in text_lower:
                    return False

        # 3. Exact ticker word-boundary match (e.g. \bTCS\b, \bRELIANCE\b)
        if len(ticker_lower) >= 2 and re.search(rf"\b{re.escape(ticker_lower)}\b", text_lower):
            return True

        # 4. Curated ticker aliases (word-boundary matched)
        aliases = {
            "RELIANCE": ["ril", "jio platforms", "reliance retail", "reliance jio", "mukesh ambani", "jio"],
            "TCS": ["tata consultancy", "tata consultancy services", "tcs ion"],
            "INFY": ["infosys"],
            "HDFCBANK": ["hdfc bank"],
            "ICICIBANK": ["icici bank"],
            "SBIN": ["sbi", "state bank of india", "state bank"],
            "BHARTIARTL": ["bharti airtel", "airtel"],
        }
        for alias in aliases.get(ticker_upper, []):
            if re.search(rf"\b{re.escape(alias)}\b", text_lower):
                return True

        # 4. Non-ambiguous multi-word prefix or single unique company root
        tokens = [t for t in clean_full.split() if t]
        if len(tokens) >= 2 and tokens[0] not in NewsCollector.AMBIGUOUS_ROOTS:
            two_word = f"{tokens[0]} {tokens[1]}"
            if len(two_word) >= 5 and re.search(rf"\b{re.escape(two_word)}\b", text_lower):
                return True
        if tokens and len(tokens[0]) >= 4 and tokens[0] not in NewsCollector.AMBIGUOUS_ROOTS:
            if re.search(rf"\b{re.escape(tokens[0])}\b", text_lower):
                return True

        return False

    def fetch_google_news_rss(self, stock: models.Stock) -> List[Dict[str, Any]]:
        """Fetches company news via Google News India Financial RSS."""
        query_company = stock.name.replace("Limited", "").replace("Ltd", "").strip()
        search_query = f"{query_company} stock financial"
        url = (
            f"https://news.google.com/rss/search?"
            f"q={requests_quote(search_query)}&hl=en-IN&gl=IN&ceid=IN:en"
        )
        logger.info(f"Fetching RSS news from Google News for {stock.ticker}: {url}")

        feed = feedparser.parse(url)
        items: List[Dict[str, Any]] = []

        now = datetime.datetime.now(datetime.timezone.utc)
        retrieved_at = now

        for entry in feed.entries:
            title = entry.get("title", "")
            if not title:
                continue

            publisher = "Google News"
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                title = parts[0].strip()
                publisher = parts[1].strip()

            link = entry.get("link", "")
            summary = entry.get("summary", "")
            if "<" in summary and ">" in summary:
                from bs4 import BeautifulSoup
                summary = BeautifulSoup(summary, "html.parser").get_text().strip()

            # Exclude social media and quote-stub pages at collection time
            if classify_publisher(publisher) == "SOCIAL_MEDIA" or self.is_quote_stub_article(title, link):
                continue

            # Filter company relevance
            combined_text = f"{title} {summary}"
            if not self.is_relevant_article(combined_text, stock):
                continue

            # Parse date and validate (no future dates beyond 24h)
            published_at = None
            if hasattr(entry, "published"):
                try:
                    p_date = date_parser.parse(entry.published)
                    if p_date.tzinfo is None:
                        p_date = p_date.replace(tzinfo=datetime.timezone.utc)
                    if p_date <= now + datetime.timedelta(days=1):
                        published_at = p_date
                except Exception:
                    published_at = None

            canonical = self.normalize_url(link)
            story_fp = self.generate_story_fingerprint(title, published_at, fallback_dt=retrieved_at)
            content_hash = self.generate_content_hash(title, publisher, published_at or retrieved_at)

            items.append({
                "headline": title,
                "publisher": publisher,
                "url": link,
                "canonical_url": canonical or link,
                "content_hash": content_hash,
                "story_fingerprint": story_fp,
                "published_at": published_at,
                "retrieved_at": retrieved_at,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": summary[:500] if summary else None
            })

        return items

    def fetch_yfinance_news(self, stock: models.Stock) -> List[Dict[str, Any]]:
        """Fetches news from yfinance ticker news."""
        items: List[Dict[str, Any]] = []
        try:
            t = yf.Ticker(stock.provider_symbol)
            news_items = t.news or []
            now = datetime.datetime.now(datetime.timezone.utc)
            retrieved_at = now

            for item in news_items:
                title = item.get("title", "")
                if not title:
                    continue
                publisher = item.get("publisher", "Yahoo Finance")
                link = item.get("link", "")
                provider_publish_time = item.get("providerPublishTime")

                # Exclude social media and quote-stub pages at collection time
                if classify_publisher(publisher) == "SOCIAL_MEDIA" or self.is_quote_stub_article(title, link):
                    continue

                # Filter company relevance
                if not self.is_relevant_article(title, stock):
                    continue

                published_at = None
                if provider_publish_time:
                    try:
                        p_date = datetime.datetime.fromtimestamp(
                            provider_publish_time, tz=datetime.timezone.utc
                        )
                        if p_date <= now + datetime.timedelta(days=1):
                            published_at = p_date
                    except Exception:
                        published_at = None

                canonical = self.normalize_url(link)
                story_fp = self.generate_story_fingerprint(title, published_at, fallback_dt=retrieved_at)
                content_hash = self.generate_content_hash(title, publisher, published_at or retrieved_at)

                items.append({
                    "headline": title,
                    "publisher": publisher,
                    "url": link,
                    "canonical_url": canonical or link,
                    "content_hash": content_hash,
                    "story_fingerprint": story_fp,
                    "published_at": published_at,
                    "retrieved_at": retrieved_at,
                    "source_type": "FINANCIAL_PORTAL",
                    "source_name": "Yahoo Finance News",
                    "excerpt": title
                })
        except Exception as e:
            logger.warning(f"Error fetching yfinance news for {stock.provider_symbol}: {e}")

        return items

    def collect_and_store(self, db: Session, stock: models.Stock) -> Dict[str, Any]:
        """Collects news from both Google News RSS and Yahoo Finance cleanly without holding DB locks open during HTTP."""
        logger.info(f"Collecting financial news for {stock.ticker} ({stock.exchange})")

        # Do not hold open DB transaction while waiting on external RSS/Yahoo feeds
        if not (db.new or db.dirty or db.deleted) and db.in_transaction():
            db.rollback()

        if not getattr(settings, "NEWS_PROVIDER_ENABLED", True):
            existing_total = (
                db.query(models.FinancialNews)
                .filter(models.FinancialNews.stock_id == stock.id)
                .count()
            )
            record_provider_event("google_news_rss", "rss_fetch", "DISABLED", error_category="NEWS_PROVIDER_DISABLED_BY_CONFIG")
            return {
                "records_ingested": 0,
                "records_skipped": 0,
                "total_records": existing_total,
                "sources_used": [],
                "fetch_errors": ["External news provider disabled via NEWS_PROVIDER_ENABLED=false."],
                "error": "News provider disabled by configuration; serving stored articles only.",
                "status": "PARTIAL" if existing_total > 0 else "FAILED",
            }

        t_news = datetime.datetime.now(datetime.timezone.utc)
        news_candidates: List[Dict[str, Any]] = []
        fetch_errors: List[str] = []

        # 1. Google News RSS
        try:
            rss_items = self.fetch_google_news_rss(stock)
            news_candidates.extend(rss_items)
        except Exception as e:
            fetch_errors.append(f"RSS:{type(e).__name__}")
            logger.error(f"Google news RSS fetch error for {stock.ticker}: {e}")

        # 2. Yahoo Finance news
        try:
            yf_items = self.fetch_yfinance_news(stock)
            news_candidates.extend(yf_items)
        except Exception as e:
            fetch_errors.append(f"YF:{type(e).__name__}")
            logger.error(f"Yahoo finance news fetch error for {stock.ticker}: {e}")

        inserted_count = 0
        skipped_count = 0

        # Serialize per-stock ingestion across threads and PostgreSQL worker transactions
        # so concurrent inserts of the same normalized URL with different headline hashes cannot race.
        with self._get_ingest_lock(stock.id):
            acquired_xact_lock = False
            try:
                if db.bind is not None and db.bind.dialect.name == "postgresql":
                    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": 710000 + int(stock.id)})
                    acquired_xact_lock = True
            except Exception:
                acquired_xact_lock = False

            existing_rows = (
                db.query(
                    models.FinancialNews.content_hash,
                    models.FinancialNews.story_fingerprint,
                    models.FinancialNews.canonical_url,
                    models.FinancialNews.url,
                    models.FinancialNews.headline,
                    models.FinancialNews.published_at,
                    models.FinancialNews.retrieved_at,
                )
                .filter(models.FinancialNews.stock_id == stock.id)
                .all()
            )
            existing_hashes = {r.content_hash for r in existing_rows if r.content_hash}
            existing_fingerprints = {r.story_fingerprint for r in existing_rows if r.story_fingerprint}
            seen_urls = set()
            seen_titles: Dict[str, List[tuple]] = {}
            for r in existing_rows:
                if r.headline:
                    existing_fingerprints.add(
                        self.generate_story_fingerprint(r.headline, r.published_at, fallback_dt=r.retrieved_at)
                    )
                self.is_duplicate_story(
                    seen_urls,
                    seen_titles,
                    r.canonical_url,
                    r.url,
                    r.headline,
                    r.published_at,
                    r.retrieved_at,
                )

            seen_hashes = set()
            seen_fingerprints = set()

            for item in news_candidates:
                h = item["content_hash"]
                ret_dt = item.get("retrieved_at")
                fp = item.get("story_fingerprint") or self.generate_story_fingerprint(
                    item["headline"], item.get("published_at"), fallback_dt=ret_dt
                )
                canon = self.normalize_url(item.get("canonical_url") or item.get("url"))

                if h in existing_hashes or h in seen_hashes or fp in existing_fingerprints or fp in seen_fingerprints:
                    skipped_count += 1
                    continue

                if self.is_duplicate_story(
                    seen_urls,
                    seen_titles,
                    canon,
                    item.get("url"),
                    item["headline"],
                    item.get("published_at"),
                    ret_dt,
                ):
                    skipped_count += 1
                    continue

                seen_hashes.add(h)
                seen_fingerprints.add(fp)

                new_record = models.FinancialNews(
                    stock_id=stock.id,
                    headline=item["headline"],
                    publisher=item["publisher"],
                    url=item["url"],
                    canonical_url=canon or item.get("canonical_url") or item["url"],
                    content_hash=h,
                    story_fingerprint=fp,
                    published_at=item["published_at"],
                    retrieved_at=ret_dt,
                    source_type=item["source_type"],
                    source_name=item["source_name"],
                    excerpt=item["excerpt"],
                )
                try:
                    with db.begin_nested():
                        db.add(new_record)
                        db.flush()
                    inserted_count += 1
                except IntegrityError:
                    # Concurrent worker inserted the same content_hash or story_fingerprint first
                    skipped_count += 1

            if inserted_count > 0:
                db.commit()
                logger.info(f"Persisted {inserted_count} new financial news articles for stock_id={stock.id}")
            elif acquired_xact_lock and not (db.new or db.dirty or db.deleted):
                db.commit()

        total_in_db = (
            db.query(models.FinancialNews)
            .filter(models.FinancialNews.stock_id == stock.id)
            .count()
        )

        status_val = "SUCCESS" if total_in_db > 0 else "NO_NEWS"
        if len(fetch_errors) == 2 and not news_candidates:
            status_val = "FAILED"
        elif fetch_errors and inserted_count == 0 and total_in_db > 0:
            status_val = "PARTIAL"

        news_ms = int((datetime.datetime.now(datetime.timezone.utc) - t_news).total_seconds() * 1000)
        record_provider_event(
            "google_news_rss",
            "rss_fetch",
            "FAILED" if status_val == "FAILED" else ("DEGRADED" if status_val == "PARTIAL" else "SUCCESS"),
            error_category=";".join(fetch_errors)[:64] if fetch_errors else None,
            latency_ms=news_ms,
        )

        return {
            "records_ingested": inserted_count,
            "records_skipped": skipped_count,
            "total_records": total_in_db,
            "sources_used": ["Google News RSS", "Yahoo Finance News"],
            "fetch_errors": fetch_errors,
            "error": "; ".join(fetch_errors) if fetch_errors else None,
            "status": status_val,
        }


def requests_quote(s: str) -> str:
    import urllib.parse
    return urllib.parse.quote(s)


news_collector = NewsCollector()
