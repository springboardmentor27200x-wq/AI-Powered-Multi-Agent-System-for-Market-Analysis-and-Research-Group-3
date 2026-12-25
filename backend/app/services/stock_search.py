import json
import os
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.schemas.stock import StockSearchResult, StockCreate


class StockSearchService:
    def __init__(self, data_file_path: Optional[str] = None):
        if data_file_path is None:
            data_file_path = os.path.join(
                os.path.dirname(__file__), "..", "data", "nse_bse_symbols.json"
            )
        self.data_file_path = os.path.abspath(data_file_path)
        self._master_symbols = self._load_master_symbols()

    def _load_master_symbols(self) -> List[dict]:
        try:
            if os.path.exists(self.data_file_path):
                with open(self.data_file_path, "r", encoding="utf-8") as f:
                    symbols = json.load(f)
                    logger.info(f"Loaded {len(symbols)} master stock symbols from {self.data_file_path}")
                    return symbols
            else:
                logger.warning(f"Master symbols file not found at {self.data_file_path}")
                return []
        except Exception as e:
            logger.error(f"Error loading master symbols: {e}")
            return []

    def format_provider_symbol(self, ticker: str, exchange: str, bse_code: Optional[str] = None) -> str:
        """Converts exchange and ticker into standard market data provider symbol."""
        exchange_upper = exchange.upper().strip()
        ticker_clean = ticker.upper().strip()
        if exchange_upper == "BSE":
            if bse_code:
                return f"{bse_code}.BO"
            return f"{ticker_clean}.BO"
        return f"{ticker_clean}.NS"

    def search(
        self,
        query: str,
        exchange: Optional[str] = None,
        db: Optional[Session] = None,
        limit: int = 20
    ) -> List[StockSearchResult]:
        """
        Searches stock symbols by ticker or company name across NSE and BSE.
        """
        if not query or len(query.strip()) < 1:
            return []

        q_clean = query.strip().upper()
        exchange_filter = exchange.upper().strip() if exchange and exchange.strip().upper() != "ALL" else None

        results: List[StockSearchResult] = []
        matched_keys = set()

        # Check existing database records first (strictly EQUITY instruments; never expose MARKET INDEX rows)
        saved_stocks_map = {}
        if db:
            try:
                db_stocks = (
                    db.query(models.Stock)
                    .filter(models.Stock.instrument_type == "EQUITY")
                    .all()
                )
                for s in db_stocks:
                    saved_stocks_map[(s.ticker.upper(), s.exchange.upper())] = s
            except Exception as e:
                logger.warning(f"Could not load saved stocks from db: {e}")

        # Search in master symbols list
        for item in self._master_symbols:
            ticker = item["ticker"].upper()
            name = item["name"].upper()
            sec_exchange = item.get("exchange", "NSE").upper()
            bse_code = item.get("bse_code")

            # Check exchange match
            if exchange_filter and sec_exchange != exchange_filter:
                # If searching BSE specifically and item has a bse_code, allow representing it as BSE
                if exchange_filter == "BSE" and bse_code:
                    sec_exchange = "BSE"
                else:
                    continue

            score = 0.0
            if ticker == q_clean:
                score = 100.0
            elif ticker.startswith(q_clean):
                score = 80.0
            elif q_clean in ticker:
                score = 60.0
            elif name.startswith(q_clean):
                score = 75.0
            elif q_clean in name:
                score = 50.0

            if score > 0:
                key = (ticker, sec_exchange)
                if key not in matched_keys:
                    matched_keys.add(key)
                    provider_sym = (
                        item.get("provider_symbol_bse", f"{bse_code}.BO" if bse_code else f"{ticker}.BO")
                        if sec_exchange == "BSE"
                        else item.get("provider_symbol_nse", f"{ticker}.NS")
                    )
                    saved = saved_stocks_map.get(key)
                    results.append(
                        StockSearchResult(
                            ticker=item["ticker"],
                            name=item["name"],
                            exchange=sec_exchange,
                            bse_code=bse_code,
                            isin=item.get("isin"),
                            sector=item.get("sector"),
                            industry=item.get("industry"),
                            provider_symbol=provider_sym,
                            match_score=score,
                            is_saved=saved is not None,
                            id=saved.id if saved else None
                        )
                    )

        # Sort by match score descending, then ticker length
        results.sort(key=lambda x: (-(x.match_score or 0.0), len(x.ticker)))

        # Also support dynamic fallback check if query looks like a specific ticker not in preloaded list
        if not results and len(q_clean) >= 2:
            dynamic_result = self._check_dynamic_symbol(q_clean, exchange_filter or "NSE")
            if dynamic_result:
                results.append(dynamic_result)

        return results[:limit]

    def _check_dynamic_symbol(self, ticker: str, exchange: str) -> Optional[StockSearchResult]:
        """Validates an unknown ticker directly with market provider."""
        import yfinance as yf
        suffix = ".BO" if exchange == "BSE" else ".NS"
        provider_sym = f"{ticker}{suffix}"
        try:
            t = yf.Ticker(provider_sym)
            info = t.info or {}
            short_name = info.get("shortName") or info.get("longName")
            if short_name:
                return StockSearchResult(
                    ticker=ticker,
                    name=short_name,
                    exchange=exchange,
                    bse_code=info.get("symbol") if exchange == "BSE" else None,
                    isin=None,
                    sector=info.get("sector"),
                    industry=info.get("industry"),
                    provider_symbol=provider_sym,
                    match_score=40.0,
                    is_saved=False,
                    id=None
                )
        except Exception:
            pass
        return None

    def get_or_create_stock(
        self,
        db: Session,
        ticker: str,
        exchange: str = "NSE",
        bse_code: Optional[str] = None
    ) -> models.Stock:
        """
        Retrieves existing stock from DB or creates it idempotently.
        """
        ticker_clean = ticker.strip().upper()
        exchange_clean = exchange.strip().upper()
        if exchange_clean.endswith("_INDEX"):
            raise ValueError("Market indices cannot be created as equity company workspace records.")

        stock = (
            db.query(models.Stock)
            .filter(
                models.Stock.ticker == ticker_clean,
                models.Stock.exchange == exchange_clean,
            )
            .first()
        )
        if stock:
            if getattr(stock, "instrument_type", "EQUITY") != "EQUITY":
                raise ValueError(f"Instrument {ticker_clean} is a market index, not a company equity.")
            return stock

        # Look up in master list
        found_meta = None
        for item in self._master_symbols:
            if item["ticker"].upper() == ticker_clean:
                found_meta = item
                break

        name = found_meta["name"] if found_meta else f"{ticker_clean} ({exchange_clean})"
        isin = found_meta.get("isin") if found_meta else None
        sector = found_meta.get("sector") if found_meta else None
        industry = found_meta.get("industry") if found_meta else None
        bse_code_val = bse_code or (found_meta.get("bse_code") if found_meta else None)

        provider_symbol = self.format_provider_symbol(ticker_clean, exchange_clean, bse_code_val)

        new_stock = models.Stock(
            ticker=ticker_clean,
            name=name,
            exchange=exchange_clean,
            isin=isin,
            sector=sector,
            industry=industry,
            currency="INR",
            provider_symbol=provider_symbol,
            bse_code=bse_code_val
        )
        try:
            db.add(new_stock)
            db.commit()
            db.refresh(new_stock)
            logger.info(f"Created new stock record: {new_stock.ticker} ({new_stock.exchange}) ID={new_stock.id}")
            return new_stock
        except IntegrityError:
            db.rollback()
            existing = (
                db.query(models.Stock)
                .filter(
                    models.Stock.ticker == ticker_clean,
                    models.Stock.exchange == exchange_clean
                )
                .first()
            )
            if existing:
                return existing
            raise


stock_search_service = StockSearchService()
