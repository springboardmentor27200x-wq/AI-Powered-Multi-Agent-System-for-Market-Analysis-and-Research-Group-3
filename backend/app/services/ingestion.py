"""Price ingestion: fetch, contract-check, validate, persist, report."""

import hashlib
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError
from app.models import DataQualityReport, Instrument, Period, PriceBar, PriceSnapshot
from app.providers.base import (
    InstrumentRef,
    ProviderContractError,
    ProviderError,
    ProviderUnavailableError,
    UnknownSymbolError,
)
from app.providers.registry import get_price_provider
from app.providers.snapshot_cache import ProviderThrottled, SnapshotCache
from app.schemas.agents import Source
from app.schemas.instruments import (
    InstrumentSummary,
    PriceBarOut,
    PriceSeriesOut,
    QualityFindingOut,
    QualityReportOut,
)
from app.validation.models import QualityStatus
from app.validation.ohlcv import assert_provider_contract, validate_and_clean

logger = logging.getLogger(__name__)
# Do not retain a second copy of the DB cache. Share concurrent in-flight misses only.
_loads = SnapshotCache[str](ttl=0, size=1, concurrency=6)


def instrument_ref(instrument: Instrument) -> InstrumentRef:
    return InstrumentRef(
        id=instrument.id,
        symbol=instrument.symbol,
        exchange=instrument.exchange.value,
        market=instrument.market.value,
        provider_symbol=instrument.provider_symbol,
        currency=instrument.currency,
        timezone=instrument.timezone,
    )


def summary_of(instrument: Instrument) -> InstrumentSummary:
    return InstrumentSummary(
        id=instrument.id,
        symbol=instrument.symbol,
        name=instrument.name,
        exchange=instrument.exchange,
        market=instrument.market,
        currency=instrument.currency,
        display=instrument.display,
    )


def _quality_out(report: DataQualityReport) -> QualityReportOut:
    return QualityReportOut(
        id=report.id,
        status=report.status.value,
        provider=report.provider,
        period=report.period,
        rows_fetched=report.rows_fetched,
        rows_stored=report.rows_stored,
        rows_dropped=report.rows_dropped,
        rows_quarantined=report.rows_quarantined,
        duplicates_removed=report.duplicates_removed,
        window_start=report.window_start,
        window_end=report.window_end,
        findings=[
            QualityFindingOut(
                code=finding["code"],
                severity=finding["severity"],
                count=finding["count"],
                message=finding["message"],
                dates=list(finding.get("dates") or []),
            )
            for finding in (report.findings or [])
        ],
        created_at=report.created_at,
    )


def _bars_of(db: Session, instrument: Instrument, report: DataQualityReport) -> list[PriceBarOut]:
    if report.window_start is None or report.window_end is None:
        return []
    rows = db.scalars(
        select(PriceBar)
        .where(
            PriceBar.instrument_id == instrument.id,
            PriceBar.date >= report.window_start,
            PriceBar.date <= report.window_end,
            PriceBar.source == report.provider,
            PriceBar.retrieved_at == (report.captured_at or report.created_at),
        )
        .order_by(PriceBar.date)
    ).all()
    return [
        PriceBarOut(
            date=row.date,
            open=row.open,
            high=row.high,
            low=row.low,
            close=row.close,
            adj_close=row.adj_close,
            volume=row.volume,
            is_adjusted=row.is_adjusted,
        )
        for row in rows
    ]


def _latest_report(db: Session, instrument: Instrument, period: Period) -> DataQualityReport | None:
    return db.scalar(
        select(DataQualityReport)
        .where(
            DataQualityReport.instrument_id == instrument.id,
            DataQualityReport.period == period,
        )
        .order_by(DataQualityReport.created_at.desc(), DataQualityReport.id.desc())
    )


def _is_fresh(report: DataQualityReport, settings: Settings) -> bool:
    if report.rows_stored == 0 or report.requested_mode != settings.provider_mode:
        return False
    created = report.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    return datetime.now(UTC) - created < timedelta(minutes=settings.price_cache_ttl_minutes)


def _series(
    instrument: Instrument,
    period: Period,
    settings: Settings,
    report: DataQualityReport,
    bars: list[PriceBarOut],
    cached: bool,
) -> PriceSeriesOut:
    return PriceSeriesOut(
        instrument=summary_of(instrument),
        period=period,
        price_basis="raw",
        source=report.provider,
        captured_at=report.captured_at.replace(tzinfo=UTC) if report.captured_at else None,
        provider_mode=settings.provider_mode,
        cached=cached,
        bars=bars,
        quality=_quality_out(report),
    )


def _persist(
    db: Session,
    instrument: Instrument,
    period: Period,
    provider_name: str,
    requested_mode: str,
    captured_at: datetime | None,
    bars: list[PriceBarOut],
    report: DataQualityReport,
) -> DataQualityReport:
    retrieved_at = datetime.now(UTC).replace(tzinfo=None)
    captured = captured_at.astimezone(UTC).replace(tzinfo=None) if captured_at else None
    if db.get_bind().dialect.name == "postgresql":
        # Concurrent chart and worker requests can replace overlapping date ranges.
        # Serialize only the write transaction for this listing.
        db.execute(select(Instrument.id).where(Instrument.id == instrument.id).with_for_update())
    if report.window_start is not None and report.window_end is not None:
        db.execute(
            delete(PriceBar).where(
                PriceBar.instrument_id == instrument.id,
                PriceBar.date >= report.window_start,
                PriceBar.date <= report.window_end,
            )
        )
    db.add_all(
        [
            PriceBar(
                instrument_id=instrument.id,
                **bar.model_dump(),
                source=provider_name,
                retrieved_at=captured or retrieved_at,
            )
            for bar in bars
        ]
    )
    stored = DataQualityReport(
        instrument_id=instrument.id,
        period=period,
        provider=provider_name,
        requested_mode=requested_mode,
        captured_at=captured,
        status=QualityStatus(report.status),
        rows_fetched=report.rows_fetched,
        rows_stored=report.rows_stored,
        rows_dropped=report.rows_dropped,
        rows_quarantined=report.rows_quarantined,
        duplicates_removed=report.duplicates_removed,
        window_start=report.window_start,
        window_end=report.window_end,
        findings=[finding.to_dict() for finding in report.findings],
        created_at=retrieved_at,
    )
    db.add(stored)
    db.flush()
    return stored


def _failed_report(
    db: Session, instrument: Instrument, period: Period, provider_name: str, message: str
) -> None:
    report = DataQualityReport(
        instrument_id=instrument.id,
        period=period,
        provider=provider_name,
        status=QualityStatus.FAILED,
        rows_fetched=0,
        rows_stored=0,
        findings=[
            {
                "code": "provider_contract_violation",
                "severity": "error",
                "count": 1,
                "message": message,
                "dates": [],
            }
        ],
    )
    db.add(report)
    db.commit()


def get_price_series(
    db: Session,
    instrument: Instrument,
    period: Period,
    *,
    settings: Settings,
    refresh: bool = False,
) -> PriceSeriesOut:
    if settings.environment == "test" and settings.provider_mode == "recorded":
        latest = _latest_report(db, instrument, period)
        if not refresh and latest is not None and _is_fresh(latest, settings):
            bars = _bars_of(db, instrument, latest)
            if len(bars) == latest.rows_stored:
                return _series(instrument, period, settings, latest, bars, cached=True)
        return _fetch(db, instrument, period, settings, None)

    feed = hashlib.sha256((settings.market_data_url or "yfinance").encode()).hexdigest()
    key = (instrument.id, period.value)

    def cached():
        # Manual refresh can bypass the normal TTL, with a brief shared cooldown.
        ttl = timedelta(seconds=30) if refresh else timedelta(
            minutes=settings.price_cache_ttl_minutes
        )
        payload = db.scalar(select(PriceSnapshot.payload).where(
            PriceSnapshot.instrument_id == key[0], PriceSnapshot.period == key[1],
            PriceSnapshot.feed == feed,
            PriceSnapshot.created_at > datetime.now(UTC).replace(tzinfo=None) - ttl,
        ))
        if payload:
            series = PriceSeriesOut.model_validate_json(payload)
            if (series.provider_mode == "live" and series.source != "recorded"
                    and series.instrument.symbol == instrument.symbol):
                series.cached = True
                return series
        return None

    if hit := cached():
        return hit
    # Waiters must not exhaust the connection pool while another request fetches data.
    db.commit()

    def load():
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SET LOCAL lock_timeout = '6s'"))
            db.execute(text("SELECT pg_advisory_xact_lock(73153, :id)"), {"id": key[0]})
        if hit := cached():
            db.commit()
            return hit.model_dump_json()
        return _fetch(db, instrument, period, settings, feed).model_dump_json()

    try:
        payload = _loads.get((db.get_bind(), feed, key), load)
    except OperationalError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) != "55P03":
            raise
        raise AppError(
            503, "provider_unavailable", "A price update is in progress. Please retry.",
            headers={"Retry-After": "5"},
        ) from exc
    except (TimeoutError, ProviderThrottled) as exc:
        db.rollback()
        raise AppError(503, "provider_unavailable", "Price service busy. Try again soon.",
                       headers={"Retry-After": "15"}) from exc
    return PriceSeriesOut.model_validate_json(payload)


def _fetch(db, instrument, period, settings, feed):
    provider = get_price_provider(settings)
    ref = instrument_ref(instrument)
    try:
        frame, meta = provider.fetch_daily(ref, period)
    except UnknownSymbolError as exc:
        raise AppError(
            502, "unknown_symbol", f"No data available for {instrument.symbol}."
        ) from exc
    except ProviderContractError as exc:
        _failed_report(db, instrument, period, provider.name, str(exc))
        raise AppError(
            502, "provider_contract_violation", "Provider metadata failed validation."
        ) from exc
    except ProviderThrottled:
        raise
    except ProviderUnavailableError as exc:
        raise AppError(
            503, "provider_unavailable", "Market data provider is currently unavailable."
        ) from exc
    except ProviderError as exc:  # pragma: no cover - defensive
        raise AppError(502, "provider_error", str(exc)) from exc

    source = meta.source or provider.name
    if feed is not None and source == "recorded":
        raise AppError(503, "provider_unavailable", "No live prices available.")
    try:
        assert_provider_contract(ref, meta)
    except ProviderContractError as exc:
        _failed_report(db, instrument, period, source, str(exc))
        raise AppError(
            502, "provider_contract_violation", "Provider metadata failed validation."
        ) from exc

    clean, report = validate_and_clean(
        frame,
        period=period,
        stale_check=settings.stale_check,
        meta=meta,
    )
    if report.status == QualityStatus.FAILED.value:
        _failed_report(db, instrument, period, source, "No usable rows after validation.")
        raise AppError(502, "no_usable_data", "No usable market data for the requested window.")

    rows = clean.astype(object).where(clean.notna(), None).to_dict("records")
    bars = [PriceBarOut(**row, is_adjusted=False) for row in rows]
    stored = _persist(
        db, instrument, period, source, settings.provider_mode, meta.captured_at, bars, report
    )
    logger.info(
        "ingested symbol=%s period=%s rows=%s status=%s",
        instrument.symbol,
        period.value,
        stored.rows_stored,
        stored.status.value,
    )
    series = _series(
        instrument,
        period,
        settings,
        stored,
        bars,
        cached=False,
    )
    series.source_url = meta.source_url
    if feed:
        db.merge(PriceSnapshot(
            instrument_id=instrument.id, period=period.value, feed=feed,
            created_at=stored.created_at, payload=series.model_dump_json(),
        ))
    db.commit()
    return series


def price_source(symbol: str, prices: PriceSeriesOut) -> Source:
    timestamp = prices.captured_at or prices.quality.created_at
    title = f"{prices.source} daily adjusted closes for {symbol}"
    if prices.source == "recorded" and not prices.captured_at:
        title += " (original capture unknown; timestamp is local retrieval)"
    return Source(
        title=title, url=prices.source_url or f"https://finance.yahoo.com/quote/{symbol}/history/",
        retrieved_at=timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=UTC),
    )
