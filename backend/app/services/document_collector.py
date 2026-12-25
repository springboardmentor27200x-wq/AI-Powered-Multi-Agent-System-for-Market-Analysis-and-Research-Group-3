import io
import ipaddress
import os
import re
import socket
import datetime
import urllib.parse
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader
from sqlalchemy.orm import Session
from backend.app.core.logging import logger
from backend.app.core.config import settings
from backend.app.db import models
from backend.app.services.provider_governance import record_provider_event

Tuple_DocumentResults = List[Dict[str, Any]]

MAX_PDF_BYTES = 10 * 1024 * 1024  # 10 MB safety ceiling per PDF inspection
MIN_MEANINGFUL_TEXT_CHARS = 20
ALLOWED_DOC_STATUSES = {"SUCCESS", "PARTIAL", "RESTRICTED", "UNAVAILABLE", "FAILED"}

_METADATA_PLACEHOLDER_PATTERNS = (
    "access restricted",
    "anti-bot",
    "direct portal access",
    "empty 0-byte",
    "html challenge",
    "stream capped",
    "below meaningful threshold",
    "could not inspect",
    "failed with http",
    "returned http",
    "timed out",
    "unparseable pdf",
    "network retrieval notice",
)


def evaluate_document_substantive_extraction(doc: Any) -> Tuple[bool, str]:
    """
    Validates whether a stored FinancialDocument contains genuine extracted filing text
    versus title echoes, short strings, or extraction error placeholders — even when status is 'SUCCESS'.
    """
    status = str(getattr(doc, "extraction_status", "") or "").strip().upper()
    summary = " ".join(str(getattr(doc, "extracted_summary", "") or "").split()).strip()
    title = " ".join(str(getattr(doc, "title", "") or "").split()).strip()
    page_cnt = getattr(doc, "page_count", None)
    raw_meta = getattr(doc, "raw_metadata", None)

    if status != "SUCCESS":
        return False, f"Extraction status is '{status or 'PENDING'}' (full body text unavailable)."

    if not summary or len(summary) < 40:
        return False, "Stored summary lacks sufficient extracted prose length (< 40 chars)."

    low = summary.lower()
    if any(p in low for p in _METADATA_PLACEHOLDER_PATTERNS):
        return False, "Stored field records portal/extraction status metadata rather than extracted filing body text."

    norm_sum = re.sub(r"[^a-z0-9]+", " ", low).strip()
    norm_title = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    if norm_title and (norm_sum == norm_title or (len(norm_sum) <= len(norm_title) + 25 and norm_title in norm_sum)):
        return False, "Stored summary repeats document title/metadata rather than extracted PDF text."

    has_pdf_excerpt_prefix = low.startswith("page ") and "excerpt:" in low
    has_positive_pages = page_cnt is not None and int(page_cnt) > 0
    has_meta_provenance = isinstance(raw_meta, dict) and len(raw_meta) > 0
    word_count = len([w for w in norm_sum.split() if len(w) > 1])

    if word_count < 8:
        return False, "Stored text contains too few substantive tokens to summarize safely."

    if has_pdf_excerpt_prefix or has_positive_pages or has_meta_provenance or len(summary) >= 120:
        return True, "Substantive PDF/filing excerpt verified."

    return False, "Missing extraction provenance (page_count/metadata) or substantive excerpt length."


def _is_disallowed_ip(ip_obj: Any) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


def validate_external_url(url: str, resolve_dns: bool = True) -> Tuple[bool, Optional[str]]:
    """Prevents SSRF by validating scheme, host, and resolved IP addresses against private/local ranges."""
    if not url or not isinstance(url, str):
        return False, "Empty or invalid URL"
    try:
        parsed = urllib.parse.urlsplit(url.strip())
    except Exception:
        return False, "Malformed URL"

    if parsed.scheme.lower() not in ("http", "https"):
        return False, f"Disallowed URL scheme '{parsed.scheme}'"

    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "Missing URL hostname"
    if host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal", ".localhost")):
        return False, f"Disallowed local/internal host '{host}'"

    # Check direct IP literal first
    try:
        ip_lit = ipaddress.ip_address(host.strip("[]"))
        if _is_disallowed_ip(ip_lit):
            return False, f"Disallowed non-public IP address '{host}'"
        return True, None
    except ValueError:
        pass

    if not resolve_dns:
        return True, None

    try:
        addr_infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme.lower() == "https" else 80))
        if not addr_infos:
            return False, f"No DNS records for host '{host}'"
        for info in addr_infos:
            ip_str = info[4][0].split("%")[0]
            try:
                ip_obj = ipaddress.ip_address(ip_str)
                if _is_disallowed_ip(ip_obj):
                    return False, f"Resolved IP '{ip_str}' for '{host}' is non-public"
            except ValueError:
                return False, f"Unparseable resolved address '{ip_str}'"
    except socket.gaierror as e:
        return False, f"DNS resolution failed for '{host}': {type(e).__name__}"

    return True, None


def _safe_http_request(
    method: str,
    url: str,
    timeout: Tuple[int, int] = (5, 10),
    stream: bool = False,
    max_redirects: int = 3,
) -> requests.Response:
    """Performs HTTP request enforcing SSRF validation on initial URL and every redirect Location."""
    curr_url = url
    for _ in range(max_redirects + 1):
        ok, err = validate_external_url(curr_url)
        if not ok:
            raise ValueError(f"SSRF_BLOCKED: {err}")
        resp = requests.request(
            method=method,
            url=curr_url,
            headers={"User-Agent": settings.USER_AGENT},
            timeout=timeout,
            stream=stream,
            allow_redirects=False,
        )
        if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
            next_url = urllib.parse.urljoin(curr_url, resp.headers["Location"])
            try:
                resp.close()
            except Exception:
                pass
            curr_url = next_url
            continue
        return resp
    raise ValueError("SSRF_BLOCKED: Too many HTTP redirects")


def derive_reporting_period(fiscal_year: Optional[str], fiscal_quarter: Optional[str]) -> Optional[str]:
    """Builds an explicit reporting period string (e.g., Q2 FY2025-26 or FY2016-17 (Apr 2016 - Mar 2017))."""
    if not fiscal_year:
        return None
    if fiscal_quarter:
        q_months = {
            "Q1": "Apr-Jun",
            "Q2": "Jul-Sep",
            "Q3": "Oct-Dec",
            "Q4": "Jan-Mar",
        }.get(fiscal_quarter.upper(), "")
        return f"{fiscal_quarter.upper()} {fiscal_year}" + (f" ({q_months})" if q_months else "")
    m = re.match(r"^FY(\d{4})-(\d{2})$", fiscal_year)
    if m:
        start_yr = int(m.group(1))
        return f"{fiscal_year} (Apr {start_yr} - Mar {start_yr + 1})"
    return fiscal_year


def extract_fiscal_year_from_document(title: str, url: str) -> Optional[str]:
    """
    Extracts fiscal year from document title or PDF filename BEFORE inspecting directory paths
    so CMS upload folders (e.g. /2022-12/ril-annual-report-2017-18.pdf) never overwrite actual report years.
    """
    filename = urllib.parse.urlsplit(url or "").path.split("/")[-1]
    candidates = [title or "", filename]

    for text in candidates:
        if not text:
            continue
        low = text.lower().replace("_", "-")
        # 1. Explicit range e.g. 2016-2017, 2017-18, 2024-25
        m_span = re.search(r"\b((?:19|20)\d{2})\s*[-/–]\s*(?:((?:19|20)\d{2})|(\d{2}))\b", low)
        if m_span:
            y1 = int(m_span.group(1))
            if 1995 <= y1 <= 2035:
                y2_full = m_span.group(2)
                y2_short = m_span.group(3)
                if y2_full:
                    y2_s = f"{int(y2_full) % 100:02d}"
                else:
                    y2_s = y2_short
                return f"FY{y1}-{y2_s}"

        # 2. Explicit FY token e.g. FY2025-26, FY26, FY 2022
        m_fy = re.search(r"\bfy\s*[-']?\s*(\d{4}|\d{2})\b", low)
        if m_fy:
            raw_yr = m_fy.group(1)
            if len(raw_yr) == 2:
                y_end = 2000 + int(raw_yr)
                return f"FY{y_end - 1}-{y_end % 100:02d}"
            return f"FY{raw_yr}"

        # 3. Single 4-digit year in title/filename e.g. Annual Report 2020
        m_yr = re.search(r"\b((?:199\d|20[0-3]\d))\b", low)
        if m_yr:
            return f"FY{m_yr.group(1)}"

    return None


class BaseDocumentAdapter(ABC):
    """Abstract adapter for retrieving financial document metadata."""

    @abstractmethod
    def fetch_documents(self, stock: models.Stock) -> Tuple_DocumentResults:
        pass


class DynamicIRScraperAdapter(BaseDocumentAdapter):
    """
    Dynamic HTML scraper adapter for official corporate Investor Relations portals.
    Genuinely scrapes official public IR pages, resolves relative URLs,
    classifies reports, and discovers newly published documents.
    """

    IR_PAGES = {
        "RELIANCE": "https://www.ril.com/investors/financial-reporting",
        "INFY": "https://www.infosys.com/investors/reports-filings/annual-report.html",
        "TCS": "https://www.tcs.com/investor-relations/financial-statements"
    }

    def fetch_documents(self, stock: models.Stock) -> Tuple_DocumentResults:
        ticker = stock.ticker.upper()
        target_url = self.IR_PAGES.get(ticker)
        if not target_url:
            return []

        logger.info(f"Dynamically scraping official IR portal for {ticker} at {target_url}")
        results: List[Dict[str, Any]] = []

        try:
            resp = _safe_http_request("GET", target_url, timeout=(5, 10))
            if resp.status_code != 200:
                logger.warning(f"Official IR portal returned HTTP {resp.status_code} for {ticker}")
                return []

            soup = BeautifulSoup(resp.text, "html.parser")
            seen_urls = set()

            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"].strip()
                if not href or ".pdf" not in href.lower():
                    continue

                full_url = urllib.parse.urljoin(target_url, href)
                ok_url, _ = validate_external_url(full_url, resolve_dns=False)
                if not ok_url or full_url in seen_urls:
                    continue
                seen_urls.add(full_url)

                link_text = a_tag.get_text(strip=True)
                url_filename = urllib.parse.urlsplit(full_url).path.split("/")[-1].replace(".pdf", "").replace("-", " ").replace("_", " ")

                title = link_text if link_text and len(link_text) > 4 else url_filename.title()
                if stock.name not in title and stock.ticker not in title:
                    title = f"{stock.ticker} - {title}"

                # Classify document type (check filename/title cleanly)
                lower_text = (title + " " + url_filename).lower()
                doc_type = "Corporate Filing"
                fiscal_quarter = None

                if "annual" in lower_text or re.search(r"\bar\b", lower_text):
                    doc_type = "Annual Report"
                elif "presentation" in lower_text or "analyst" in lower_text:
                    doc_type = "Investor Presentation"
                elif "quarter" in lower_text or re.search(r"\bq[1-4]\b", lower_text):
                    doc_type = "Quarterly Result"

                q_match = re.search(r"\b(q[1-4])\b", lower_text)
                if q_match:
                    fiscal_quarter = q_match.group(1).upper()

                # Extract fiscal year from title/filename FIRST (never from CMS upload directory e.g. /2022-12/)
                fiscal_year = extract_fiscal_year_from_document(title, full_url)
                reporting_period = derive_reporting_period(fiscal_year, fiscal_quarter)

                # Never infer publication_date from Akamai/CMS upload directories or retrieval date.
                # Only populate when explicit ISO YYYY-MM-DD appears in title/filename.
                pub_date = None
                iso_match = re.search(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b", f"{title} {url_filename}")
                if iso_match:
                    try:
                        pub_date = datetime.date(int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3)))
                    except Exception:
                        pub_date = None

                results.append({
                    "title": title[:500],
                    "document_type": doc_type,
                    "fiscal_year": fiscal_year,
                    "fiscal_quarter": fiscal_quarter,
                    "reporting_period": reporting_period,
                    "publication_date": pub_date,
                    "source_url": full_url,
                    "source_name": f"Official Investor Relations - {stock.name}",
                    "file_format": "PDF",
                    "extraction_status": "PENDING"
                })

            logger.info(f"Discovered {len(results)} dynamic documents from {ticker} IR page")
            return results[:10]  # Return top 10 discovered reports

        except Exception as e:
            logger.warning(f"Dynamic IR scraping exception for {ticker}: {e}")
            return []


class OfficialIRDocumentAdapter(BaseDocumentAdapter):
    """
    Adapter providing verified official investor relations report documents (Annual Reports,
    Investor Presentations, Audited Statements) from public corporate IR archives.
    Serves as verified baseline catalog and fallback if dynamic scraping is blocked.
    """

    OFFICIAL_IR_CATALOG = {
        "RELIANCE": [
            {
                "title": "RIL Media Release and Financial Results - Q2 FY2025-26",
                "document_type": "Quarterly Result",
                "fiscal_year": "FY2025-26",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2025, 10, 17),
                "source_url": "https://www.ril.com/Upload/InvestorRelations/Financial-Results-Q2-FY26.pdf",
                "source_name": "Official Investor Relations - Reliance Industries",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "RIL Analyst Presentation - Q2 FY2025-26",
                "document_type": "Investor Presentation",
                "fiscal_year": "FY2025-26",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2025, 10, 17),
                "source_url": "https://www.ril.com/Upload/InvestorRelations/Analyst-Presentation-Q2-FY26.pdf",
                "source_name": "Official Investor Relations - Reliance Industries",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "RIL Media Release and Financial Results - Q1 FY2025-26",
                "document_type": "Quarterly Result",
                "fiscal_year": "FY2025-26",
                "fiscal_quarter": "Q1",
                "publication_date": datetime.date(2025, 7, 19),
                "source_url": "https://www.ril.com/Upload/InvestorRelations/Financial-Results-Q1-FY26.pdf",
                "source_name": "Official Investor Relations - Reliance Industries",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "Reliance Industries Limited - Integrated Annual Report 2024-25",
                "document_type": "Annual Report",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": None,
                "publication_date": datetime.date(2025, 8, 8),
                "source_url": "https://rilstaticasset.akamaized.net/sites/default/files/2025-08/RIL-Integrated-Annual-Report-2024-25.pdf",
                "source_name": "Official Investor Relations - Reliance Industries",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "Reliance Industries Limited - Integrated Annual Report 2023-24",
                "document_type": "Annual Report",
                "fiscal_year": "FY2023-24",
                "fiscal_quarter": None,
                "publication_date": datetime.date(2024, 8, 7),
                "source_url": "https://www.ril.com/Upload/InvestorRelations/RIL-Integrated-Annual-Report-2023-24.pdf",
                "source_name": "Official Investor Relations - Reliance Industries",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "RIL Media Release and Financial Results - Q2 FY2024-25",
                "document_type": "Quarterly Result",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2024, 10, 14),
                "source_url": "https://www.ril.com/Upload/InvestorRelations/Financial-Results-Q2-FY25.pdf",
                "source_name": "Official Investor Relations - Reliance Industries",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "RIL Analyst Presentation - Q2 FY2024-25",
                "document_type": "Investor Presentation",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2024, 10, 14),
                "source_url": "https://www.ril.com/Upload/InvestorRelations/Analyst-Presentation-Q2-FY25.pdf",
                "source_name": "Official Investor Relations - Reliance Industries",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            }
        ],
        "TCS": [
            {
                "title": "TCS Financial Results Press Release - Q2 FY2025-26",
                "document_type": "Quarterly Result",
                "fiscal_year": "FY2025-26",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2025, 10, 9),
                "source_url": "https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2025-26/q2/press-release.pdf",
                "source_name": "Official Investor Relations - Tata Consultancy Services",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "TCS Earnings Presentation - Q2 FY2025-26",
                "document_type": "Investor Presentation",
                "fiscal_year": "FY2025-26",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2025, 10, 9),
                "source_url": "https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2025-26/q2/earnings-presentation.pdf",
                "source_name": "Official Investor Relations - Tata Consultancy Services",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "Tata Consultancy Services Limited - Annual Report 2024-25",
                "document_type": "Annual Report",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": None,
                "publication_date": datetime.date(2025, 6, 2),
                "source_url": "https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2024-25/ar/annual-report-2024-2025.pdf",
                "source_name": "Official Investor Relations - Tata Consultancy Services",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "Tata Consultancy Services Limited - Annual Report 2023-24",
                "document_type": "Annual Report",
                "fiscal_year": "FY2023-24",
                "fiscal_quarter": None,
                "publication_date": datetime.date(2024, 6, 1),
                "source_url": "https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2023-24/ar/annual-report-2023-2024.pdf",
                "source_name": "Official Investor Relations - Tata Consultancy Services",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "TCS Financial Results Press Release - Q2 FY2024-25",
                "document_type": "Quarterly Result",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2024, 10, 10),
                "source_url": "https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2024-25/q2/press-release.pdf",
                "source_name": "Official Investor Relations - Tata Consultancy Services",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "TCS Earnings Presentation - Q2 FY2024-25",
                "document_type": "Investor Presentation",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2024, 10, 10),
                "source_url": "https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2024-25/q2/earnings-presentation.pdf",
                "source_name": "Official Investor Relations - Tata Consultancy Services",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            }
        ],
        "INFY": [
            {
                "title": "Infosys Q2 FY26 Investor Presentation",
                "document_type": "Investor Presentation",
                "fiscal_year": "FY2025-26",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2025, 10, 16),
                "source_url": "https://www.infosys.com/investors/reports-filings/quarterly-results/2025-2026/q2/documents/investor-presentation.pdf",
                "source_name": "Official Investor Relations - Infosys Limited",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "Infosys Limited - Integrated Annual Report 2024-25",
                "document_type": "Annual Report",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": None,
                "publication_date": datetime.date(2025, 5, 26),
                "source_url": "https://www.infosys.com/investors/reports-filings/annual-report/annual/annual-report-2025.pdf",
                "source_name": "Official Investor Relations - Infosys Limited",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "Infosys Limited - Integrated Annual Report 2023-24",
                "document_type": "Annual Report",
                "fiscal_year": "FY2023-24",
                "fiscal_quarter": None,
                "publication_date": datetime.date(2024, 5, 27),
                "source_url": "https://www.infosys.com/investors/reports-filings/annual-report/annual/annual-report-2024.pdf",
                "source_name": "Official Investor Relations - Infosys Limited",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "Infosys Financial Performance - Q2 FY2024-25 Fact Sheet",
                "document_type": "Quarterly Result",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2024, 10, 17),
                "source_url": "https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q2/documents/fact-sheet.pdf",
                "source_name": "Official Investor Relations - Infosys Limited",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            },
            {
                "title": "Infosys Q2 FY25 Investor Presentation",
                "document_type": "Investor Presentation",
                "fiscal_year": "FY2024-25",
                "fiscal_quarter": "Q2",
                "publication_date": datetime.date(2024, 10, 17),
                "source_url": "https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q2/documents/investor-presentation.pdf",
                "source_name": "Official Investor Relations - Infosys Limited",
                "discovery_mode": "VERIFIED_OFFICIAL_ARCHIVE"
            }
        ]
    }

    def fetch_documents(self, stock: models.Stock) -> Tuple_DocumentResults:
        ticker = stock.ticker.upper()
        return self.OFFICIAL_IR_CATALOG.get(ticker, [])


class ExchangeDisclosureAdapter(BaseDocumentAdapter):
    """
    Adapter for official exchange disclosures and announcements.
    Respects anti-bot protections; records official links marked RESTRICTED.
    """

    def fetch_documents(self, stock: models.Stock) -> Tuple_DocumentResults:
        exchange_name = stock.exchange.upper()
        scrip_id = stock.bse_code if exchange_name == "BSE" and stock.bse_code else stock.ticker

        if exchange_name == "BSE":
            source_url = f"https://www.bseindia.com/corporates/anndet_new.aspx?scrip_cd={scrip_id}"
            source_name = "BSE Corporate Announcements"
        else:
            source_url = f"https://www.nseindia.com/companies-listing/corporate-filings-announcements?symbol={stock.ticker}"
            source_name = "NSE Corporate Announcements"

        return [
            {
                "title": f"{stock.name} - Official {exchange_name} Corporate Filings & Regulatory Announcements",
                "document_type": "Corporate Announcement",
                "fiscal_year": None,
                "fiscal_quarter": None,
                "publication_date": None,
                "source_url": source_url,
                "source_name": source_name,
                "extraction_status": "RESTRICTED",
                "extracted_summary": (
                    f"Direct portal access for {exchange_name} corporate filings. "
                    "Automated crawling restricted by exchange anti-bot policies; direct official link maintained."
                ),
                "file_format": "HTML"
            }
        ]


class DocumentCollector:
    """Orchestrates dynamic scraping, metadata extraction, PDF inspection, and storage."""

    def __init__(self):
        self.adapters: List[BaseDocumentAdapter] = [
            DynamicIRScraperAdapter(),
            OfficialIRDocumentAdapter(),
            ExchangeDisclosureAdapter()
        ]

    def _extract_pdf_metadata_and_text(self, url: str) -> Dict[str, Any]:
        """
        Inspects headers, validates SSRF boundaries on target and redirects, enforces streaming caps,
        and classifies extraction_status strictly into SUCCESS, PARTIAL, RESTRICTED, UNAVAILABLE, or FAILED.
        """
        result: Dict[str, Any] = {
            "file_size_bytes": None,
            "page_count": None,
            "extraction_status": "PENDING",
            "extracted_summary": None,
            "raw_metadata": {},
            "publication_date": None,
        }

        ok_url, ssrf_err = validate_external_url(url)
        if not ok_url:
            result["extraction_status"] = "UNAVAILABLE"
            result["extracted_summary"] = f"Blocked unsafe or unresolvable URL: {ssrf_err}"
            return result

        try:
            # 1. Inspect headers first (with redirect SSRF validation)
            head_resp = _safe_http_request("HEAD", url, timeout=(5, 6))
            if head_resp.status_code == 200:
                content_len = head_resp.headers.get("Content-Length")
                if content_len and content_len.isdigit():
                    result["file_size_bytes"] = int(content_len)
            elif head_resp.status_code in (401, 403, 429):
                result["extraction_status"] = "RESTRICTED"
                result["extracted_summary"] = f"Document endpoint returned HTTP {head_resp.status_code} (access restricted)."
                return result
            elif head_resp.status_code in (404, 410):
                result["extraction_status"] = "UNAVAILABLE"
                result["extracted_summary"] = f"Document endpoint returned HTTP {head_resp.status_code}."
                return result
            elif head_resp.status_code >= 500:
                result["extraction_status"] = "FAILED"
                result["extracted_summary"] = f"Upstream server error HTTP {head_resp.status_code}."
                return result

            # 2. Bounded streaming download
            get_resp = _safe_http_request("GET", url, timeout=(5, 10), stream=True)
            try:
                if get_resp.status_code in (401, 403, 429):
                    result["extraction_status"] = "RESTRICTED"
                    result["extracted_summary"] = f"Document download returned HTTP {get_resp.status_code} (access restricted)."
                    return result
                if get_resp.status_code in (404, 410):
                    result["extraction_status"] = "UNAVAILABLE"
                    result["extracted_summary"] = f"Document download returned HTTP {get_resp.status_code}."
                    return result
                if get_resp.status_code >= 500 or get_resp.status_code != 200:
                    result["extraction_status"] = "FAILED"
                    result["extracted_summary"] = f"Document download failed with HTTP {get_resp.status_code}."
                    return result

                content_type = (get_resp.headers.get("Content-Type") or "").lower()
                if "text/html" in content_type:
                    result["extraction_status"] = "RESTRICTED"
                    result["extracted_summary"] = "Endpoint served HTML challenge or gateway page instead of PDF binary."
                    return result

                header_len = get_resp.headers.get("Content-Length")
                if result["file_size_bytes"] is None and header_len and header_len.isdigit():
                    result["file_size_bytes"] = int(header_len)

                pdf_bytes = io.BytesIO()
                total_read = 0
                truncated = False
                for chunk in get_resp.iter_content(chunk_size=32768):
                    if not chunk:
                        continue
                    remaining = MAX_PDF_BYTES - total_read
                    if len(chunk) > remaining:
                        pdf_bytes.write(chunk[:remaining])
                        total_read += remaining
                        truncated = True
                        break
                    pdf_bytes.write(chunk)
                    total_read += len(chunk)
                    if total_read >= MAX_PDF_BYTES:
                        truncated = True
                        break
            finally:
                try:
                    get_resp.close()
                except Exception:
                    pass

            if result["file_size_bytes"] and total_read < result["file_size_bytes"]:
                truncated = True
            if result["file_size_bytes"] is None and total_read > 0 and not truncated:
                result["file_size_bytes"] = total_read

            if total_read == 0:
                result["extraction_status"] = "FAILED"
                result["extracted_summary"] = "Empty 0-byte response body received from document URL."
                return result

            pdf_bytes.seek(0)
            try:
                reader = PdfReader(pdf_bytes)
                page_cnt = len(reader.pages)
                result["page_count"] = page_cnt
                if reader.metadata:
                    meta_clean = {k: str(v)[:120] for k, v in dict(reader.metadata).items() if v}
                    result["raw_metadata"] = meta_clean
                    cdate = str(meta_clean.get("/CreationDate") or "")
                    m_pdf_dt = re.search(r"D:(20\d{2})(\d{2})(\d{2})", cdate)
                    if m_pdf_dt:
                        try:
                            result["publication_date"] = datetime.date(
                                int(m_pdf_dt.group(1)), int(m_pdf_dt.group(2)), int(m_pdf_dt.group(3))
                            )
                        except ValueError:
                            pass

                # Extract meaningful text across up to first 2 pages
                extracted_parts: List[str] = []
                for p_idx in range(min(page_cnt, 2)):
                    p_txt = reader.pages[p_idx].extract_text() or ""
                    clean_txt = " ".join(p_txt.split())
                    if clean_txt:
                        extracted_parts.append(clean_txt)
                combined_text = " ".join(extracted_parts).strip()

                if page_cnt > 0 and len(combined_text) >= MIN_MEANINGFUL_TEXT_CHARS and not truncated:
                    result["extraction_status"] = "SUCCESS"
                    result["extracted_summary"] = f"Page 1 Excerpt: {combined_text[:350]}"
                elif page_cnt > 0:
                    result["extraction_status"] = "PARTIAL"
                    result["extracted_summary"] = (
                        f"Partial PDF inspection ({page_cnt} pages detected"
                        + (", size-capped stream" if truncated else ", limited extractable text")
                        + f"): {combined_text[:280]}" if combined_text else
                        f"PDF parsed ({page_cnt} pages), but extractable text was below meaningful threshold or stream was size-capped."
                    )
                else:
                    result["extraction_status"] = "FAILED"
                    result["extracted_summary"] = "PDF structure contained zero readable pages."

            except Exception as pdf_err:
                logger.debug(f"pypdf extraction notice for {url}: {pdf_err}")
                if truncated:
                    result["extraction_status"] = "PARTIAL"
                    result["extracted_summary"] = (
                        f"Stream capped at {total_read // 1024} KB of {result['file_size_bytes'] or 'unknown'} bytes; "
                        "trailing PDF cross-reference table incomplete for full text extraction."
                    )
                else:
                    result["extraction_status"] = "FAILED"
                    result["extracted_summary"] = f"Corrupt or unparseable PDF content: {type(pdf_err).__name__}"

        except ValueError as ssrf_exc:
            result["extraction_status"] = "UNAVAILABLE"
            result["extracted_summary"] = str(ssrf_exc)[:160]
        except requests.Timeout as t_exc:
            result["extraction_status"] = "FAILED"
            result["extracted_summary"] = f"Document request timed out: {type(t_exc).__name__}"
        except Exception as e:
            logger.debug(f"Could not inspect document at {url}: {e}")
            result["extraction_status"] = "UNAVAILABLE"
            result["extracted_summary"] = f"Network retrieval notice: {type(e).__name__}"

        return result

    def collect_and_store(self, db: Session, stock: models.Stock) -> Dict[str, Any]:
        """Collects financial documents across adapters and stores/updates idempotently without holding DB locks open."""
        logger.info(f"Collecting financial documents for {stock.ticker} ({stock.exchange})")

        if not (db.new or db.dirty or db.deleted) and db.in_transaction():
            db.rollback()

        if not getattr(settings, "DOCUMENT_SCRAPER_ENABLED", True):
            total_in_db = (
                db.query(models.FinancialDocument)
                .filter(models.FinancialDocument.stock_id == stock.id)
                .count()
            )
            record_provider_event("ir_documents", "document_fetch", "DISABLED", error_category="DOCUMENT_SCRAPER_DISABLED_BY_CONFIG")
            return {
                "records_ingested": 0,
                "records_skipped": 0,
                "total_records": total_in_db,
                "status": "NO_DOCUMENTS" if total_in_db == 0 else "SUCCESS",
                "adapter_errors": ["Document scraper disabled via DOCUMENT_SCRAPER_ENABLED=false."],
            }

        t_doc = datetime.datetime.now(datetime.timezone.utc)
        all_doc_items: List[Dict[str, Any]] = []
        adapter_errors: List[str] = []
        for adapter in self.adapters:
            try:
                items = adapter.fetch_documents(stock)
                all_doc_items.extend(items)
            except Exception as e:
                adapter_errors.append(f"{adapter.__class__.__name__}: {type(e).__name__}")
                logger.error(f"Error in document adapter {adapter.__class__.__name__}: {e}")

        existing_docs = (
            db.query(models.FinancialDocument)
            .filter(models.FinancialDocument.stock_id == stock.id)
            .all()
        )
        existing_by_url = {d.source_url: d for d in existing_docs}

        retrieved_time = datetime.datetime.now(datetime.timezone.utc)
        new_records: List[models.FinancialDocument] = []
        updated_count = 0
        skipped_count = 0

        for doc in all_doc_items:
            url = doc["source_url"]
            rep_period = doc.get("reporting_period") or derive_reporting_period(
                doc.get("fiscal_year"), doc.get("fiscal_quarter")
            )
            if url in existing_by_url:
                ex = existing_by_url[url]
                # Idempotent non-destructive backfill of missing reporting_period
                if rep_period and not getattr(ex, "reporting_period", None):
                    ex.reporting_period = rep_period
                    updated_count += 1
                else:
                    skipped_count += 1
                continue

            file_format = doc.get("file_format", "PDF")
            status = doc.get("extraction_status", "PENDING")
            summary = doc.get("extracted_summary")
            file_size = doc.get("file_size_bytes")
            page_count = doc.get("page_count")
            raw_meta = dict(doc.get("raw_metadata") or {})
            pub_date = doc.get("publication_date")

            # Inspect and extract text from PDF if accessible
            if file_format == "PDF" and status == "PENDING":
                pdf_meta = self._extract_pdf_metadata_and_text(url)
                status = pdf_meta["extraction_status"]
                file_size = pdf_meta["file_size_bytes"]
                page_count = pdf_meta["page_count"]
                if pdf_meta["extracted_summary"]:
                    summary = pdf_meta["extracted_summary"]
                if pdf_meta.get("publication_date") and pub_date is None:
                    pub_date = pdf_meta["publication_date"]
                raw_meta.update(pdf_meta["raw_metadata"])

            record = models.FinancialDocument(
                stock_id=stock.id,
                title=doc["title"],
                document_type=doc["document_type"],
                publication_date=pub_date,
                fiscal_year=doc.get("fiscal_year"),
                fiscal_quarter=doc.get("fiscal_quarter"),
                reporting_period=rep_period,
                source_url=url,
                source_name=doc["source_name"],
                file_format=file_format,
                file_size_bytes=file_size,
                page_count=page_count,
                extraction_status=status,
                extracted_summary=summary,
                raw_metadata=raw_meta,
                retrieved_at=retrieved_time
            )
            new_records.append(record)
            existing_by_url[url] = record

        if new_records:
            db.bulk_save_objects(new_records)
            db.commit()
            logger.info(f"Persisted {len(new_records)} new financial documents for stock_id={stock.id}")
        elif updated_count > 0:
            db.commit()

        total_in_db = (
            db.query(models.FinancialDocument)
            .filter(models.FinancialDocument.stock_id == stock.id)
            .count()
        )

        overall_status = "SUCCESS" if total_in_db > 0 else ("FAILED" if adapter_errors else "NO_DOCUMENTS")
        doc_ms = int((datetime.datetime.now(datetime.timezone.utc) - t_doc).total_seconds() * 1000)
        record_provider_event(
            "ir_documents",
            "document_fetch",
            "FAILED" if overall_status == "FAILED" else ("DEGRADED" if adapter_errors else "SUCCESS"),
            error_category=";".join(adapter_errors)[:64] if adapter_errors else None,
            latency_ms=doc_ms,
        )
        return {
            "records_ingested": len(new_records),
            "records_skipped": skipped_count,
            "total_records": total_in_db,
            "status": overall_status,
            "adapter_errors": adapter_errors,
        }


document_collector = DocumentCollector()
