import datetime
from abc import ABC, abstractmethod
from typing import List, Tuple, Optional, Dict, Any
import pandas as pd
import numpy as np
import yfinance as yf
from sqlalchemy.orm import Session
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.services.provider_governance import record_provider_event


class BaseMarketDataProvider(ABC):
    """Abstract base class for replaceable market data providers."""

    @abstractmethod
    def fetch_ohlcv(
        self,
        provider_symbol: str,
        period: str = "1y"
    ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """
        Fetches OHLCV dataframe and metadata.
        Returns:
            (DataFrame with columns ['Date', 'Open', 'High', 'Low', 'Close', 'Adj Close', 'Volume'], metadata_dict)
        """
        pass


class YFinanceMarketDataProvider(BaseMarketDataProvider):
    """Market data provider using yfinance."""

    def fetch_ohlcv(
        self,
        provider_symbol: str,
        period: str = "1y"
    ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        logger.info(f"Fetching market data from yfinance for {provider_symbol} (period={period})")
        ticker = yf.Ticker(provider_symbol)
        df = ticker.history(period=period, auto_adjust=False)

        metadata: Dict[str, Any] = {
            "source": "yfinance",
            "provider_symbol": provider_symbol,
            "period": period,
            "retrieved_at": datetime.datetime.now(datetime.timezone.utc),
            "info": {}
        }

        try:
            # Extract basic fast_info/info if available
            fast_info = getattr(ticker, "fast_info", None)
            if fast_info:
                metadata["info"]["market_cap"] = getattr(fast_info, "market_cap", None)
                metadata["info"]["currency"] = getattr(fast_info, "currency", "INR")
                metadata["info"]["previous_close"] = getattr(fast_info, "previous_close", None)
        except Exception as e:
            logger.debug(f"Could not extract fast_info for {provider_symbol}: {e}")

        if df.empty:
            logger.warning(f"No OHLCV data returned for {provider_symbol}")
            return pd.DataFrame(), metadata

        df = df.reset_index()
        # Normalize column names
        rename_map = {
            "Date": "date",
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Adj Close": "adj_close",
            "Volume": "volume"
        }
        df = df.rename(columns={col: rename_map.get(col, col) for col in df.columns})
        return df, metadata


class MarketDataValidator:
    """Validates financial OHLCV records for integrity and consistency."""

    @staticmethod
    def validate_and_clean_dataframe(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
        validation_issues: List[str] = []
        if df.empty:
            return df, ["Dataframe is empty"]

        initial_count = len(df)

        # 1. Ensure required columns exist
        required_cols = ["date", "open", "high", "low", "close", "volume"]
        missing_cols = [c for c in required_cols if c not in df.columns]
        if missing_cols:
            return pd.DataFrame(), [f"Missing required columns: {missing_cols}"]

        # 2. Convert date to python date objects (strip timezone if present)
        df["date"] = pd.to_datetime(df["date"]).dt.date

        # 3. Deduplicate dates (keep last)
        duplicates = df.duplicated(subset=["date"], keep="last")
        dup_count = int(duplicates.sum())
        if dup_count > 0:
            validation_issues.append(f"Dropped {dup_count} duplicate date rows")
            df = df.drop_duplicates(subset=["date"], keep="last")

        # 4. Filter missing / NaN values in OHLCV
        null_mask = df[["open", "high", "low", "close", "volume"]].isna().any(axis=1)
        null_count = int(null_mask.sum())
        if null_count > 0:
            validation_issues.append(f"Dropped {null_count} rows with NaN values")
            df = df[~null_mask]

        # 5. Validate non-positive prices and non-negative volume
        positive_price_mask = (
            (df["open"] > 0) &
            (df["high"] > 0) &
            (df["low"] > 0) &
            (df["close"] > 0) &
            (df["volume"] >= 0)
        )
        invalid_price_count = int((~positive_price_mask).sum())
        if invalid_price_count > 0:
            validation_issues.append(f"Dropped {invalid_price_count} rows with non-positive prices or negative volume")
            df = df[positive_price_mask]

        # 6. Validate OHLC relationship consistency:
        # High must be >= Low, Open, Close
        # Low must be <= High, Open, Close
        consistent_ohlc_mask = (
            (df["high"] >= df["low"]) &
            (df["high"] >= df["open"]) &
            (df["high"] >= df["close"]) &
            (df["low"] <= df["open"]) &
            (df["low"] <= df["close"])
        )
        inconsistent_count = int((~consistent_ohlc_mask).sum())
        if inconsistent_count > 0:
            validation_issues.append(
                f"Dropped {inconsistent_count} rows with inconsistent OHLC relationship (High < Low/Open/Close or Low > Open/Close)"
            )
            df = df[consistent_ohlc_mask]

        # Sort chronologically
        df = df.sort_values(by="date").reset_index(drop=True)
        cleaned_count = len(df)
        logger.info(f"OHLCV validation complete: {initial_count} input rows -> {cleaned_count} valid rows. Issues: {validation_issues}")

        return df, validation_issues


class MarketDataCollector:
    """Orchestrates market data fetching, validation, and idempotent persistence."""

    def __init__(self, provider: Optional[BaseMarketDataProvider] = None):
        self.provider = provider or YFinanceMarketDataProvider()
        self.validator = MarketDataValidator()

    def collect_and_store(
        self,
        db: Session,
        stock: models.Stock,
        period: str = "1y"
    ) -> Dict[str, Any]:
        """
        Retrieves, validates, and stores OHLCV data for the given stock.
        Guarantees idempotent persistence.
        """
        # Do not hold DB transaction open while fetching market data over network
        if not (db.new or db.dirty or db.deleted) and db.in_transaction():
            db.rollback()

        if not getattr(settings, "MARKET_DATA_PROVIDER_ENABLED", True):
            existing_total = (
                db.query(models.MarketPrice)
                .filter(models.MarketPrice.stock_id == stock.id)
                .count()
            )
            record_provider_event("yfinance", "ohlcv_fetch", "DISABLED", error_category="MARKET_DATA_DISABLED_BY_CONFIG")
            return {
                "records_ingested": 0,
                "records_skipped": 0,
                "total_records": existing_total,
                "validation_issues": ["External market data provider is disabled by configuration (MARKET_DATA_PROVIDER_ENABLED=false)."],
                "error": "Market data provider disabled by configuration; serving stored database records only.",
                "source": "disabled_by_config",
                "status": "FAILED",
            }

        t_fetch = datetime.datetime.now(datetime.timezone.utc)
        raw_df, metadata = self.provider.fetch_ohlcv(stock.provider_symbol, period=period)
        fetch_ms = int((datetime.datetime.now(datetime.timezone.utc) - t_fetch).total_seconds() * 1000)
        if raw_df.empty:
            record_provider_event(
                "yfinance",
                "ohlcv_fetch",
                "FAILED",
                error_category="EMPTY_OR_PROVIDER_ERROR",
                latency_ms=fetch_ms,
            )
            existing_total = (
                db.query(models.MarketPrice)
                .filter(models.MarketPrice.stock_id == stock.id)
                .count()
            )
            return {
                "records_ingested": 0,
                "records_skipped": 0,
                "total_records": existing_total,
                "validation_issues": [metadata.get("error") or "No OHLCV data returned by provider"],
                "error": metadata.get("error") or "Empty OHLCV response from market data provider",
                "source": metadata.get("source", "unknown"),
                "status": "FAILED",
            }

        clean_df, issues = self.validator.validate_and_clean_dataframe(raw_df)
        if clean_df.empty:
            existing_total = (
                db.query(models.MarketPrice)
                .filter(models.MarketPrice.stock_id == stock.id)
                .count()
            )
            return {
                "records_ingested": 0,
                "records_skipped": 0,
                "total_records": existing_total,
                "validation_issues": issues,
                "error": "; ".join(issues) if issues else "All fetched OHLCV rows failed validation",
                "source": metadata.get("source", "unknown"),
                "status": "FAILED",
            }

        retrieval_time = metadata["retrieved_at"]
        source_name = metadata.get("source", "yfinance")

        # Load existing dates for this stock in DB
        existing_records = (
            db.query(models.MarketPrice.date)
            .filter(models.MarketPrice.stock_id == stock.id)
            .all()
        )
        existing_dates = {r[0] for r in existing_records}

        new_records: List[models.MarketPrice] = []
        skipped_count = 0

        for _, row in clean_df.iterrows():
            row_date = row["date"]
            if row_date in existing_dates:
                skipped_count += 1
                continue

            new_record = models.MarketPrice(
                stock_id=stock.id,
                date=row_date,
                open=round(float(row["open"]), 4),
                high=round(float(row["high"]), 4),
                low=round(float(row["low"]), 4),
                close=round(float(row["close"]), 4),
                adj_close=round(float(row["adj_close"]), 4) if "adj_close" in row and pd.notna(row["adj_close"]) else None,
                volume=int(row["volume"]),
                source=source_name,
                retrieved_at=retrieval_time
            )
            new_records.append(new_record)

        if new_records:
            db.bulk_save_objects(new_records)
            db.commit()
            logger.info(f"Persisted {len(new_records)} new market price records for stock_id={stock.id}")

        record_provider_event("yfinance", "ohlcv_fetch", "SUCCESS", latency_ms=fetch_ms)

        total_in_db = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == stock.id)
            .count()
        )

        return {
            "records_ingested": len(new_records),
            "records_skipped": skipped_count,
            "total_records": total_in_db,
            "validation_issues": issues,
            "source": source_name,
            "retrieved_at": retrieval_time,
            "status": "SUCCESS"
        }

    def compute_summary(self, db: Session, stock_id: int) -> Dict[str, Any]:
        """Calculates latest financial summary statistics from stored records."""
        prices = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == stock_id)
            .order_by(models.MarketPrice.date.desc())
            .limit(2)
            .all()
        )
        if not prices:
            return {
                "latest_price": None,
                "previous_close": None,
                "change": None,
                "change_percent": None,
                "day_high": None,
                "day_low": None,
                "latest_volume": None,
                "latest_trading_date": None,
                "data_points_count": 0
            }

        latest = prices[0]
        prev = prices[1] if len(prices) > 1 else None

        latest_price = float(latest.close)
        prev_close = float(prev.close) if prev else float(latest.open)
        change = round(latest_price - prev_close, 2)
        change_pct = round((change / prev_close) * 100, 2) if prev_close else 0.0

        count = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == stock_id)
            .count()
        )

        return {
            "latest_price": latest_price,
            "previous_close": prev_close,
            "change": change,
            "change_percent": change_pct,
            "day_high": float(latest.high),
            "day_low": float(latest.low),
            "latest_volume": int(latest.volume),
            "latest_trading_date": latest.date,
            "retrieved_at": latest.retrieved_at,
            "data_points_count": count,
            "source": latest.source
        }


market_data_collector = MarketDataCollector()
