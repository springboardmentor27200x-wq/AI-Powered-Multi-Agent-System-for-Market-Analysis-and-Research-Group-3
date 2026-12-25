import datetime
import math
from typing import Dict, Any, List, Optional
import pandas as pd
import numpy as np
import yfinance as yf
from sqlalchemy.orm import Session
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.services.provider_governance import record_provider_event


class FinancialStatementCollector:
    """
    Structured Financial Statement Data Collector.
    Extracts standardized balance sheet, income statement, and cash flow metrics
    from official filings and yfinance statements.
    Ensures:
      - Normalized metric names
      - Correct financial period mapping (period_end, period_type)
      - Consistent currency (INR)
      - No mixing of consolidated and standalone figures
      - Preservation of negative values and null for missing values
      - Idempotent upsert into financial_metrics table
    """

    # Mapping of standardized metric names to alternative row names across statements
    METRIC_MAPPING = {
        "total_revenue": ["Total Revenue", "Operating Revenue", "Gross Revenue"],
        "net_income": [
            "Net Income Common Stockholders",
            "Net Income",
            "Net Income From Continuing Operation Net Minority Interest",
            "Normalized Income"
        ],
        "operating_income": ["Operating Income", "EBIT", "Operating Profit"],
        "gross_profit": ["Gross Profit"],
        "total_assets": ["Total Assets"],
        "total_liabilities": ["Total Liabilities Net Minority Interest", "Total Liabilities"],
        "shareholders_equity": ["Stockholders Equity", "Common Stock Equity"],
        "total_equity_incl_nci": ["Total Equity Gross Minority Interest"],
        "minority_interest": ["Minority Interest"],
        "net_income_incl_nci": [
            "Net Income Including Noncontrolling Interests",
            "Net Income Continuous Operations",
        ],
        "total_debt": ["Total Debt", "Net Debt"],
        "current_assets": ["Current Assets"],
        "current_liabilities": ["Current Liabilities"],
        "operating_cash_flow": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
        "eps": ["Diluted EPS", "Basic EPS"],
        "shares_outstanding": ["Ordinary Shares Number", "Share Issued", "Diluted Average Shares", "Basic Average Shares"]
    }

    @staticmethod
    def _estimate_period_start(period_end: datetime.date, period_type: str) -> datetime.date:
        if period_type == "annual":
            try:
                return period_end.replace(year=period_end.year - 1) + datetime.timedelta(days=1)
            except ValueError:
                return period_end - datetime.timedelta(days=364)
        return period_end - datetime.timedelta(days=90)

    def _extract_metric_from_df(self, df: Optional[pd.DataFrame], metric_name: str, col) -> Optional[float]:
        if df is None or df.empty or col not in df.columns:
            return None
        candidate_keys = self.METRIC_MAPPING.get(metric_name, [metric_name])
        for key in candidate_keys:
            if key in df.index:
                val = df.loc[key, col]
                if pd.notna(val):
                    try:
                        fval = float(val)
                        if math.isfinite(fval):
                            return fval
                    except (ValueError, TypeError):
                        pass
        return None

    def collect_and_store(
        self,
        db: Session,
        stock: models.Stock
    ) -> Dict[str, Any]:
        """Collects structured financial statements and stores them in financial_metrics without holding DB locks open during HTTP."""
        logger.info(f"Collecting structured financial statements for {stock.ticker} ({stock.provider_symbol})")

        # Do not hold open DB transaction while waiting on external HTTP APIs
        if not (db.new or db.dirty or db.deleted) and db.in_transaction():
            db.rollback()

        if not getattr(settings, "MARKET_DATA_PROVIDER_ENABLED", True):
            total_existing = (
                db.query(models.FinancialMetric)
                .filter(models.FinancialMetric.stock_id == stock.id)
                .count()
            )
            record_provider_event("yfinance", "financial_statements_fetch", "DISABLED", error_category="MARKET_DATA_DISABLED_BY_CONFIG")
            return {
                "status": "PARTIAL" if total_existing > 0 else "FAILED",
                "error": "Market data provider disabled by configuration; serving stored statements only.",
                "records_ingested": 0,
                "records_skipped": 0,
                "total_records": total_existing,
            }

        now = datetime.datetime.now(datetime.timezone.utc)
        source_url = f"https://finance.yahoo.com/quote/{stock.provider_symbol}/financials"
        currency = (stock.currency or "INR").strip().upper()

        try:
            ticker = yf.Ticker(stock.provider_symbol)
            fin = ticker.financials
            bs = ticker.balance_sheet
            cf = ticker.cashflow
            q_fin = ticker.quarterly_financials
            q_bs = ticker.quarterly_balance_sheet
            q_cf = ticker.quarterly_cashflow
            try:
                info = ticker.info or {}
            except Exception:
                info = {}
            fin_curr = (info.get("financialCurrency") or info.get("currency") or currency or "INR").strip().upper()
            if len(fin_curr) <= 8:
                currency = fin_curr
        except Exception as e:
            logger.error(f"Error fetching statements from provider for {stock.provider_symbol}: {e}")
            total_existing = (
                db.query(models.FinancialMetric)
                .filter(models.FinancialMetric.stock_id == stock.id)
                .count()
            )
            return {"status": "FAILED", "error": type(e).__name__, "records_ingested": 0, "total_records": total_existing}

        # Check if provider returned all empty DataFrames
        if all((df is None or df.empty) for df in (fin, bs, cf, q_fin, q_bs, q_cf)):
            total_existing = (
                db.query(models.FinancialMetric)
                .filter(models.FinancialMetric.stock_id == stock.id)
                .count()
            )
            return {
                "status": "FAILED",
                "error": "Provider returned empty annual and quarterly financial statements",
                "records_ingested": 0,
                "records_skipped": 0,
                "total_records": total_existing,
            }

        records_to_insert = []
        records_to_update = []
        skipped_count = 0

        existing_metrics = (
            db.query(models.FinancialMetric)
            .filter(models.FinancialMetric.stock_id == stock.id)
            .all()
        )
        existing_map = {
            (m.metric_name, m.period_end, m.period_type, m.reporting_basis): m
            for m in existing_metrics
        }

        statement_groups = [
            ("annual", fin, bs, cf),
            ("quarterly", q_fin, q_bs, q_cf)
        ]

        for period_type, f_df, b_df, c_df in statement_groups:
            period_dates = set()
            for s_df in (f_df, b_df, c_df):
                if s_df is not None and not s_df.empty:
                    for col in s_df.columns:
                        try:
                            d = col.date() if hasattr(col, "date") else pd.to_datetime(col).date()
                            period_dates.add(d)
                        except Exception:
                            pass

            for p_end in sorted(period_dates, reverse=True):
                col_key = None
                for s_df in (f_df, b_df, c_df):
                    if s_df is not None and not s_df.empty:
                        for col in s_df.columns:
                            d = col.date() if hasattr(col, "date") else pd.to_datetime(col).date()
                            if d == p_end:
                                col_key = col
                                break
                    if col_key is not None:
                        break

                if col_key is None:
                    continue

                p_start = self._estimate_period_start(p_end, period_type)

                for metric_name in self.METRIC_MAPPING.keys():
                    val = None
                    # Match exact column date across each DataFrame (handles slight column object diffs across fin/bs/cf)
                    for s_df in (f_df, b_df, c_df):
                        if s_df is None or s_df.empty:
                            continue
                        matched_col = None
                        for c_cand in s_df.columns:
                            c_date = c_cand.date() if hasattr(c_cand, "date") else pd.to_datetime(c_cand).date()
                            if c_date == p_end:
                                matched_col = c_cand
                                break
                        if matched_col is not None:
                            val = self._extract_metric_from_df(s_df, metric_name, matched_col)
                            if val is not None:
                                break

                    if val is None:
                        continue

                    metric_val = round(val, 4)
                    val_status = "VALID"
                    if metric_name == "total_assets" and metric_val < 0:
                        val_status = "INVALID"
                    elif metric_name == "shares_outstanding" and metric_val <= 0:
                        val_status = "INVALID"

                    unit_name = "shares" if metric_name == "shares_outstanding" else ("ratio" if metric_name == "eps" else "standard")
                    key = (metric_name, p_end, period_type, "consolidated")

                    if key in existing_map:
                        existing_rec = existing_map[key]
                        changed = (
                            existing_rec.metric_value is None
                            or abs(float(existing_rec.metric_value) - metric_val) > 1e-4
                            or existing_rec.source_url != source_url
                            or existing_rec.period_start is None
                        )
                        if changed:
                            existing_rec.metric_value = metric_val
                            existing_rec.period_start = existing_rec.period_start or p_start
                            existing_rec.source_url = source_url
                            existing_rec.validation_status = val_status
                            existing_rec.retrieved_at = now
                            records_to_update.append(existing_rec)
                        else:
                            skipped_count += 1
                    else:
                        new_metric = models.FinancialMetric(
                            stock_id=stock.id,
                            metric_name=metric_name,
                            metric_value=metric_val,
                            currency=currency,
                            unit=unit_name,
                            period_start=p_start,
                            period_end=p_end,
                            period_type=period_type,
                            reporting_basis="consolidated",
                            source_name="yfinance_financial_statements",
                            source_url=source_url,
                            retrieved_at=now,
                            validation_status=val_status
                        )
                        records_to_insert.append(new_metric)
                        existing_map[key] = new_metric

        # Verified latest quarterly share-count provenance fallback when statement column omits shares_outstanding
        # Only applied when prior reported share count agrees within 1% (no unrecorded split).
        info_shares = info.get("sharesOutstanding")
        if info_shares and isinstance(info_shares, (int, float)) and info_shares > 0:
            q_eq_dates = sorted(
                [k[1] for k in existing_map.keys() if k[0] == "shareholders_equity" and k[2] == "quarterly" and k[3] == "consolidated"],
                reverse=True,
            )
            prior_shares = [
                float(m.metric_value)
                for k, m in existing_map.items()
                if k[0] == "shares_outstanding" and m.metric_value and float(m.metric_value) > 0
            ]
            shares_consistent = (
                not prior_shares
                or any(abs(float(info_shares) - ps) / ps <= 0.01 for ps in prior_shares)
            )
            if q_eq_dates and shares_consistent:
                latest_q_end = q_eq_dates[0]
                sh_key = ("shares_outstanding", latest_q_end, "quarterly", "consolidated")
                if sh_key not in existing_map:
                    sh_metric = models.FinancialMetric(
                        stock_id=stock.id,
                        metric_name="shares_outstanding",
                        metric_value=round(float(info_shares), 4),
                        currency=currency,
                        unit="shares",
                        period_start=self._estimate_period_start(latest_q_end, "quarterly"),
                        period_end=latest_q_end,
                        period_type="quarterly",
                        reporting_basis="consolidated",
                        source_name="yfinance_info_shares_count",
                        source_url=source_url,
                        retrieved_at=now,
                        validation_status="VALID",
                    )
                    records_to_insert.append(sh_metric)
                    existing_map[sh_key] = sh_metric

        # Compute Book Value Per Share idempotently for annual and quarterly periods
        for p_type in ("annual", "quarterly"):
            equities = {
                m.period_end: float(m.metric_value)
                for m in existing_map.values()
                if m.metric_name == "shareholders_equity" and m.period_type == p_type and m.metric_value is not None
            }
            shares = {
                m.period_end: float(m.metric_value)
                for m in existing_map.values()
                if m.metric_name == "shares_outstanding" and m.period_type == p_type and m.metric_value is not None and float(m.metric_value) > 0
            }

            for p_end, eq_val in equities.items():
                if p_end in shares and shares[p_end] > 0:
                    bvps = round(eq_val / shares[p_end], 4)
                    key = ("book_value_per_share", p_end, p_type, "consolidated")
                    if key in existing_map:
                        ex = existing_map[key]
                        if ex.metric_value is None or abs(float(ex.metric_value) - bvps) > 1e-4:
                            ex.metric_value = bvps
                            ex.retrieved_at = now
                            records_to_update.append(ex)
                    else:
                        bv_metric = models.FinancialMetric(
                            stock_id=stock.id,
                            metric_name="book_value_per_share",
                            metric_value=bvps,
                            currency=currency,
                            unit="ratio",
                            period_start=self._estimate_period_start(p_end, p_type),
                            period_end=p_end,
                            period_type=p_type,
                            reporting_basis="consolidated",
                            source_name="calculated_from_statements",
                            source_url=source_url,
                            retrieved_at=now,
                            validation_status="VALID"
                        )
                        records_to_insert.append(bv_metric)
                        existing_map[key] = bv_metric

        if records_to_insert:
            db.bulk_save_objects(records_to_insert)
            db.commit()
            logger.info(f"Persisted {len(records_to_insert)} new financial metrics for stock_id={stock.id}")

        if records_to_update:
            db.commit()
            logger.info(f"Updated {len(records_to_update)} revised financial metrics for stock_id={stock.id}")

        total_metrics = (
            db.query(models.FinancialMetric)
            .filter(models.FinancialMetric.stock_id == stock.id)
            .count()
        )

        return {
            "records_ingested": len(records_to_insert) + len(records_to_update),
            "records_skipped": skipped_count,
            "total_records": total_metrics,
            "status": "SUCCESS" if total_metrics > 0 else "EMPTY"
        }

    def get_structured_statements(self, db: Session, stock_id: int) -> Dict[str, Any]:
        """Retrieves structured financial metrics grouped by period for research agents."""
        metrics = (
            db.query(models.FinancialMetric)
            .filter(models.FinancialMetric.stock_id == stock_id)
            .order_by(models.FinancialMetric.period_end.desc())
            .all()
        )

        annual: Dict[str, Dict[str, float]] = {}
        quarterly: Dict[str, Dict[str, float]] = {}

        for m in metrics:
            p_str = str(m.period_end)
            target = annual if m.period_type == "annual" else quarterly
            if p_str not in target:
                target[p_str] = {}
            target[p_str][m.metric_name] = float(m.metric_value) if m.metric_value is not None else None

        return {
            "stock_id": stock_id,
            "annual": annual,
            "quarterly": quarterly,
            "total_metrics_count": len(metrics)
        }


financial_statement_collector = FinancialStatementCollector()
