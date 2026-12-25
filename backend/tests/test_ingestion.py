from sqlalchemy import func, select

from app.models import DataQualityReport, Instrument, Period, PriceBar
from app.services.ingestion import get_price_series


def _instrument(db, symbol: str, exchange: str = "NSE") -> Instrument:
    return db.scalar(
        select(Instrument).where(
            Instrument.symbol == symbol, Instrument.exchange == exchange
        )
    )


def test_ingestion_persists_bars_and_quality_row(db_session, app_settings, seeded):
    instrument = _instrument(db_session, "RELIANCE")
    series = get_price_series(
        db_session, instrument, Period.Y1, settings=app_settings, refresh=True
    )

    assert series.cached is False
    assert series.source == "recorded"
    assert series.quality.status == "ok"
    stored = db_session.scalar(
        select(func.count()).select_from(PriceBar).where(
            PriceBar.instrument_id == instrument.id
        )
    )
    assert stored == len(series.bars)
    assert series.quality.rows_stored == stored
    assert series.quality.window_start == series.bars[0].date
    assert series.quality.window_end == series.bars[-1].date


def test_ingestion_is_idempotent(db_session, app_settings, seeded):
    instrument = _instrument(db_session, "TCS")
    first = get_price_series(
        db_session, instrument, Period.Y1, settings=app_settings, refresh=True
    )
    second = get_price_series(
        db_session, instrument, Period.Y1, settings=app_settings, refresh=True
    )

    assert len(first.bars) == len(second.bars)
    rows = db_session.scalar(
        select(func.count()).select_from(PriceBar).where(
            PriceBar.instrument_id == instrument.id
        )
    )
    assert rows == len(first.bars)
    reports = db_session.scalar(
        select(func.count()).select_from(DataQualityReport).where(
            DataQualityReport.instrument_id == instrument.id
        )
    )
    assert reports == 2


def test_adjusted_close_is_recorded_but_not_used_for_close(db_session, app_settings, seeded):
    instrument = _instrument(db_session, "AAPL", "NASDAQ")
    series = get_price_series(
        db_session, instrument, Period.Y1, settings=app_settings, refresh=True
    )
    bar = db_session.scalars(
        select(PriceBar)
        .where(PriceBar.instrument_id == instrument.id)
        .order_by(PriceBar.date)
        .limit(1)
    ).one()

    assert bar.is_adjusted is False
    assert series.price_basis == "raw"
    assert bar.adj_close is not None
    assert bar.close == series.bars[0].close


def test_quality_findings_are_json_serialisable(db_session, app_settings, seeded):
    instrument = _instrument(db_session, "MSFT", "NASDAQ")
    get_price_series(db_session, instrument, Period.Y2, settings=app_settings, refresh=True)
    report = db_session.scalars(
        select(DataQualityReport).order_by(DataQualityReport.id.desc()).limit(1)
    ).one()
    assert isinstance(report.findings, list)


def test_live_outage_never_returns_fixtures(seeded, app_settings, monkeypatch):
    import pytest

    from app.errors import AppError
    from app.providers.base import ProviderUnavailableError
    from app.providers.yfinance_provider import YFinanceProvider

    calls = []

    def offline(self, ref, period):
        calls.append(period)
        raise ProviderUnavailableError("offline")

    monkeypatch.setattr(YFinanceProvider, "fetch_daily", offline)
    instrument = _instrument(seeded, "AAPL", "NASDAQ")
    live = app_settings.model_copy(update={"provider_mode": "live"})
    get_price_series(seeded, instrument, Period.Y1, settings=app_settings)
    with pytest.raises(AppError, match="unavailable"):
        get_price_series(seeded, instrument, Period.Y1, settings=live)
    assert calls == [Period.Y1]


def test_overlapping_windows_do_not_mix_provider_data(seeded, app_settings, monkeypatch):
    from dataclasses import replace
    from datetime import UTC, datetime

    from app.providers.recorded_provider import RecordedProvider
    from app.providers.yfinance_provider import YFinanceProvider

    instrument = _instrument(seeded, "AAPL", "NASDAQ")
    original = get_price_series(seeded, instrument, Period.Y2, settings=app_settings)

    def live_closes(self, ref, period):
        frame, meta = RecordedProvider(app_settings.fixtures_dir).fetch_daily(ref, period)
        frame["adj_close"] = 10
        return frame, replace(meta, source="yfinance", captured_at=datetime.now(UTC))

    monkeypatch.setattr(YFinanceProvider, "fetch_daily", live_closes)
    live = app_settings.model_copy(update={"provider_mode": "live"})
    get_price_series(seeded, instrument, Period.Y1, settings=live)
    after = get_price_series(seeded, instrument, Period.Y2, settings=app_settings)
    assert not after.cached
    assert after.bars == original.bars


def test_live_snapshots_isolate_period_and_feed(seeded, app_settings, monkeypatch):
    from dataclasses import replace

    from app.providers.gateway import GatewayPrices
    from app.providers.recorded_provider import RecordedProvider
    from app.providers.yfinance_provider import YFinanceProvider

    calls = []

    def prices(self, ref, period):
        calls.append((self.name, period))
        frame, meta = RecordedProvider(app_settings.fixtures_dir).fetch_daily(ref, period)
        return frame, replace(meta, source=self.name)

    monkeypatch.setattr(YFinanceProvider, "fetch_daily", prices)
    monkeypatch.setattr(GatewayPrices, "fetch_daily", prices)
    instrument = _instrument(seeded, "AAPL", "NASDAQ")
    settings = app_settings.model_copy(update={"provider_mode": "live"})
    initial = get_price_series(seeded, instrument, Period.Y1, settings=settings)
    longer = get_price_series(seeded, instrument, Period.Y2, settings=settings)
    cached = get_price_series(seeded, instrument, Period.Y1, settings=settings, refresh=True)
    assert cached.cached and cached.bars == initial.bars
    assert len(longer.bars) > len(cached.bars)
    licensed = settings.model_copy(update={"market_data_url": "https://example.org"})
    fresh = get_price_series(seeded, instrument, Period.Y1, settings=licensed)
    assert not fresh.cached and fresh.source == "gateway"
    assert calls == [("yfinance", Period.Y1), ("yfinance", Period.Y2), ("gateway", Period.Y1)]
