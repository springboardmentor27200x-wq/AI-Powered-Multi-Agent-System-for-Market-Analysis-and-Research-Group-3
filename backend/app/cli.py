"""Command line utilities: seed, validate, record.

Usage::

    python -m app.cli seed
    python -m app.cli validate RELIANCE --exchange NSE --period 2Y --json
    python -m app.cli record AAPL --period 5Y
"""

import argparse
import contextlib
import csv
import json
import sys
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_sessionmaker
from app.models import Exchange, Instrument, Market, Period
from app.providers.base import (
    EXPECTED_CURRENCY,
    EXPECTED_TIMEZONE,
    InstrumentRef,
    ProviderError,
    ProviderUnavailableError,
)
from app.providers.recorded_provider import write_fixture
from app.providers.yfinance_provider import YFinanceProvider
from app.validation.models import QualityStatus
from app.validation.ohlcv import assert_provider_contract, validate_and_clean

MARKET_BY_EXCHANGE = {
    Exchange.NSE: Market.IN,
    Exchange.BSE: Market.IN,
    Exchange.NYSE: Market.US,
    Exchange.NASDAQ: Market.US,
}
EXIT_BY_STATUS = {
    QualityStatus.OK.value: 0,
    QualityStatus.DEGRADED.value: 1,
    QualityStatus.FAILED.value: 2,
}


def provider_symbol_for(symbol: str, exchange: Exchange) -> str:
    if exchange == Exchange.NSE:
        return f"{symbol}.NS"
    if exchange == Exchange.BSE:
        return f"{symbol}.BO"
    return symbol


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


def _session() -> Session:
    return get_sessionmaker()()


def seed_instruments(session: Session, universe_path) -> tuple[int, int, int]:
    """Insert/refresh the universe; returns ``(inserted, updated, unchanged)``."""
    inserted = unchanged = updated = 0
    with universe_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            exchange = Exchange(row["exchange"].strip())
            market = MARKET_BY_EXCHANGE[exchange]
            symbol = row["symbol"].strip()
            values = {
                "name": row["name"].strip(),
                "sector": (row.get("sector") or "").strip() or None,
                "market": market,
                "currency": EXPECTED_CURRENCY[market.value],
                "timezone": EXPECTED_TIMEZONE[market.value],
                "provider_symbol": provider_symbol_for(symbol, exchange),
            }
            existing = session.scalar(
                select(Instrument).where(
                    Instrument.symbol == symbol, Instrument.exchange == exchange
                )
            )
            if existing is None:
                session.add(Instrument(symbol=symbol, exchange=exchange, **values))
                inserted += 1
            elif any(getattr(existing, key) != value for key, value in values.items()):
                for key, value in values.items():
                    setattr(existing, key, value)
                updated += 1
            else:
                unchanged += 1
    session.commit()
    return inserted, updated, unchanged


def _seed(args: argparse.Namespace, settings: Settings, session: Session) -> int:
    if settings.provider_mode == "live":
        from app.services.catalog import sync_catalog

        counts = sync_catalog(session, settings)
        for source, count in counts.items():
            print(f"{source}: {count} listings synced" if count else f"{source}: refresh failed")
        return 0 if counts and all(counts.values()) else 1
    inserted, updated, unchanged = seed_instruments(session, settings.universe_path)
    print(f"{inserted} inserted, {updated} updated, {unchanged} unchanged")
    return 0


def _find(session: Session, symbol: str, exchange: Exchange | None) -> Instrument:
    query = select(Instrument).where(Instrument.symbol == symbol.upper())
    if exchange is not None:
        query = query.where(Instrument.exchange == exchange)
    instrument = session.scalar(query)
    if instrument is None:
        label = f"{symbol} on {exchange.value}" if exchange else symbol
        raise SystemExit(f"Instrument {label} not found. Run `python -m app.cli seed` first.")
    return instrument


def _report_payload(instrument: Instrument, period: Period, report, source: str, meta) -> dict:
    return {
        "instrument": {
            "symbol": instrument.symbol,
            "exchange": instrument.exchange.value,
            "market": instrument.market.value,
            "provider_symbol": instrument.provider_symbol,
            "currency": instrument.currency,
        },
        "period": period.value,
        "source": source,
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "provider_meta": {
            "captured_at": meta.captured_at.isoformat() if meta and meta.captured_at else None,
            "currency": meta.currency if meta else None,
            "timezone": meta.timezone if meta else None,
            "as_of": (meta.as_of.isoformat() if meta and meta.as_of else None),
        },
        "quality": report.to_dict(),
    }


def _validate(args: argparse.Namespace, settings: Settings, session: Session) -> int:
    instrument = _find(session, args.symbol, Exchange(args.exchange) if args.exchange else None)
    period = Period(args.period)
    ref = instrument_ref(instrument)

    from app.providers.registry import get_price_provider

    provider = get_price_provider(settings)
    # Keep stdout parseable: provider chatter goes to stderr.
    with contextlib.redirect_stdout(sys.stderr):
        try:
            frame, meta = provider.fetch_daily(ref, period)
        except ProviderError as exc:
            print(f"Cannot fetch {ref.provider_symbol}: {exc}", file=sys.stderr)
            return 2
    try:
        assert_provider_contract(ref, meta)
    except ProviderError as exc:
        print(f"Provider contract violation: {exc}", file=sys.stderr)
        return 2
    _, report = validate_and_clean(
        frame,
        period=period,
        today=date.fromisoformat(args.today) if args.today else None,
        stale_check=settings.stale_check,
        meta=meta,
    )
    payload = _report_payload(instrument, period, report, meta.source or provider.name, meta)

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"{instrument.symbol} ({instrument.exchange.value}) period={period.value}")
        print(f"  status          : {report.status}")
        print(f"  rows fetched    : {report.rows_fetched}")
        print(f"  rows stored     : {report.rows_stored}")
        print(f"  rows dropped    : {report.rows_dropped}")
        print(f"  rows quarantine : {report.rows_quarantined}")
        print(f"  window          : {report.window_start} -> {report.window_end}")
        for finding in report.findings:
            print(f"  - [{finding.severity.value}] {finding.code.value}: {finding.message}")
    return EXIT_BY_STATUS[report.status]


def _record(args: argparse.Namespace, settings: Settings, session: Session) -> int:
    instrument = _find(session, args.symbol, Exchange(args.exchange) if args.exchange else None)
    period = Period(args.period)
    ref = instrument_ref(instrument)

    provider = YFinanceProvider()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            frame, meta = provider.fetch_daily(ref, period)
    except ProviderUnavailableError as exc:
        print(f"Cannot record {ref.provider_symbol}: {exc}", file=sys.stderr)
        return 2
    except ProviderError as exc:
        print(f"Cannot record {ref.provider_symbol}: {exc}", file=sys.stderr)
        return 2

    payload = {
        "currency": meta.currency or instrument.currency,
        "exchange": instrument.exchange.value,
        "timezone": meta.timezone or instrument.timezone,
        "fifty_two_week_high": meta.fifty_two_week_high,
        "fifty_two_week_low": meta.fifty_two_week_low,
        "captured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "period": period.value,
    }
    csv_path, meta_path = write_fixture(settings.fixtures_dir, ref.provider_symbol, frame, payload)
    print(f"Recorded {len(frame)} rows -> {csv_path}")
    print(f"Updated metadata -> {meta_path}")
    return 0


def _fundamentals(args, settings, session):
    from app.schemas.agents import AnalysisInput
    from app.services.fundamentals import analyze

    instrument = _find(session, args.symbol, Exchange(args.exchange) if args.exchange else None)
    result = analyze(AnalysisInput(instrument=instrument_ref(instrument),
                                   as_of=args.as_of or datetime.now(UTC).date()), settings, session)
    print(result.model_dump_json(indent=2))
    return 2 if result.status == "unavailable" else 0


def _technical(args, settings, session):
    from app.errors import AppError
    from app.services.technical import analyze

    instrument = _find(session, args.symbol, Exchange(args.exchange) if args.exchange else None)
    try:
        result = analyze(session, instrument, Period(args.period), settings)
    except AppError as exc:
        print(exc.message, file=sys.stderr)
        return 2
    print(result.model_dump_json(indent=2))
    return 2 if result.status == "unavailable" else 0


def _news(args, settings, session):
    from app.services.news import analyze

    instrument = _find(session, args.symbol, Exchange(args.exchange) if args.exchange else None)
    result = analyze(instrument, settings, args.as_of, Period(args.period))
    print(result.model_dump_json(indent=2))
    return 2 if result.status == "unavailable" else 0


def _risk(args, settings, session):
    from pathlib import Path

    from pydantic import TypeAdapter

    from app.services.risk import Evidence, analyze

    instrument = _find(session, args.symbol, Exchange(args.exchange) if args.exchange else None)
    adapter = TypeAdapter(Evidence)
    try:
        evidence = [adapter.validate_json(Path(path).read_bytes()) for path in args.evidence]
        if len({item.agent for item in evidence}) != len(evidence):
            raise ValueError("Supply at most one result from each specialist")
        result = analyze(session, instrument, Period(args.period), settings, evidence)
    except (ValueError, OSError) as exc:
        print(f"Invalid risk analysis input: {exc}", file=sys.stderr)
        return 2
    print(result.model_dump_json(indent=2))
    return 2 if result.status == "unavailable" else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    seed = sub.add_parser("seed", help="sync active equity listings from the configured feed")
    seed.set_defaults(handler=_seed)

    validate = sub.add_parser("validate", help="fetch and validate prices for one instrument")
    validate.add_argument("symbol")
    validate.add_argument("--exchange", choices=[e.value for e in Exchange])
    validate.add_argument("--period", choices=[p.value for p in Period], default=Period.Y2.value)
    validate.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    validate.add_argument("--json", action="store_true", help="print the report as JSON")
    validate.set_defaults(handler=_validate)

    fundamentals = sub.add_parser("fundamentals", help="analyze annual fundamentals")
    fundamentals.add_argument("symbol")
    fundamentals.add_argument("--exchange", choices=[e.value for e in Exchange])
    fundamentals.add_argument("--as-of", type=date.fromisoformat)
    fundamentals.set_defaults(handler=_fundamentals)

    news = sub.add_parser("news", help="analyze dated financial news headlines")
    news.add_argument("symbol")
    news.add_argument("--exchange", choices=[e.value for e in Exchange])
    news.add_argument("--as-of", type=date.fromisoformat)
    news.add_argument("--period", choices=[p.value for p in Period], default=Period.Y1.value)
    news.set_defaults(handler=_news)

    risk = sub.add_parser("risk", help="calculate historical volatility and drawdown")
    risk.add_argument("symbol")
    risk.add_argument("--exchange", choices=[e.value for e in Exchange])
    risk.add_argument("--period", choices=[p.value for p in Period], default=Period.Y2.value)
    risk.add_argument("--evidence", action="append", default=[], metavar="AGENT_RESULT.json")
    risk.set_defaults(handler=_risk)

    technical = sub.add_parser("technical", help="analyze validated daily adjusted closes")
    technical.add_argument("symbol")
    technical.add_argument("--exchange", choices=[e.value for e in Exchange])
    technical.add_argument("--period", choices=[p.value for p in Period], default=Period.Y2.value)
    technical.set_defaults(handler=_technical)

    record = sub.add_parser("record", help="record a live fixture for offline use")
    record.add_argument("symbol")
    record.add_argument("--exchange", choices=[e.value for e in Exchange])
    record.add_argument("--period", choices=[p.value for p in Period], default=Period.Y5.value)
    record.set_defaults(handler=_record)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    if args.handler is _record and (
        settings.environment == "production" or settings.market_data_url
    ):
        print("Fixture recording is only available for local development.", file=sys.stderr)
        return 2
    try:
        session = _session()
    except OperationalError as exc:  # pragma: no cover - defensive
        print(f"Database not available: {exc}", file=sys.stderr)
        return 2
    try:
        return args.handler(args, settings, session)
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
