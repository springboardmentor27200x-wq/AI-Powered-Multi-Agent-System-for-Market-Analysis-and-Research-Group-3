"""Standalone annual fundamentals analysis."""

from datetime import date
from statistics import median

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, SessionTransactionOrigin

from app.config import Settings
from app.models import Instrument
from app.providers.base import ProviderUnavailableError
from app.providers.fundamentals import load_statements
from app.providers.snapshot_cache import ProviderThrottled
from app.schemas.agents import (
    AnalysisInput,
    FundamentalResult,
    PeerComparisonRow,
    SectorBenchmark,
    Source,
)
from app.services.ingestion import instrument_ref

# Compare operating peers using unitless margins for comparable fiscal years.
PEERS = {"TCS.NS": "INFY.NS", "INFY.NS": "TCS.NS", "V": "MA", "MA": "V", "KO": "PEP", "PEP": "KO"}


def annual_ratios(current: dict, prior: dict, cap: float | None) -> tuple[dict, list[str]]:
    ratios = {}
    limitations = []

    def divide(name, numerator, denominator):
        if numerator is None or denominator is None or denominator <= 0:
            label, base = {
                "net_margin": ("Net margin", "total revenue"),
                "revenue_growth": ("Revenue growth", "prior revenue"),
                "long_term_borrowings_to_equity": ("Long-term debt ratio", "book equity"),
                "debt_to_equity": ("Debt to equity", "book equity"),
                "roe": ("Return on equity", "average book equity"),
                "price_to_annual_earnings": ("Price to earnings", "annual net income"),
                "price_to_book": ("Price to book", "book equity"),
            }[name]
            if denominator is None:
                reason = f"{base} is missing"
            elif denominator <= 0:
                reason = f"{base} is zero or negative"
            elif name.startswith("price_to_"):
                reason = "a market value in the reporting currency is missing"
            else:
                reason = "required financial data is missing"
            limitations.append(f"{label} is unavailable because {reason}.")
        else:
            ratios[name] = numerator / denominator

    revenue = current.get("revenue")
    previous = prior.get("revenue")
    if revenue is not None and previous is not None:
        divide("revenue_growth", revenue - previous, previous)
    else:
        operating = current.get("operating_revenue")
        prior_operating = prior.get("operating_revenue")
        if operating is not None and prior_operating is not None and prior_operating > 0:
            ratios["operating_revenue_growth"] = (operating - prior_operating) / prior_operating
            limitations.append("Total revenue was unavailable for one or both fiscal years.")
        else:
            divide("revenue_growth", None, previous)
    equity = current.get("equity")
    opening = prior.get("equity")
    average = (opening + equity) / 2 if opening is not None and equity is not None else None
    divide("net_margin", current.get("income"), revenue)
    if "long_term_borrowings" in current and "debt" not in current:
        divide("long_term_borrowings_to_equity", current["long_term_borrowings"], equity)
        limitations.append("SEC debt coverage includes current and noncurrent long-term borrowings")
    else:
        divide("debt_to_equity", current.get("debt"), equity)
    divide("roe", current.get("income"), average)
    divide("price_to_annual_earnings", cap, current.get("income"))
    divide("price_to_book", cap, equity)
    return ratios, limitations


def _median(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    return median(clean) if clean else None


def _release_catalog_read(db: Session, settings: Settings) -> None:
    """Return the connection before a live fetch or a wait for another request."""
    transaction = db.get_transaction()
    if (
        settings.provider_mode == "live"
        and transaction is not None
        and transaction.origin is SessionTransactionOrigin.AUTOBEGIN
        and not (db.dirty or db.new or db.deleted)
    ):
        # Application sessions keep loaded listing attributes after commit.
        db.commit()


def compute_sector_benchmark(
    db: Session,
    request: AnalysisInput,
    result: FundamentalResult,
    settings: Settings,
    provider_sector: str | None = None,
) -> None:
    target = db.get(Instrument, request.instrument.id)
    if target is None:
        target = db.scalar(
            select(Instrument).where(
                Instrument.provider_symbol == request.instrument.provider_symbol
            )
        )
    if target is None:
        _release_catalog_read(db, settings)
        return
    sector = target.sector or provider_sector
    if not sector:
        _release_catalog_read(db, settings)
        return
    # The exchange directories omit sectors. Fill gaps from verified current
    # statements, without overriding a sector supplied by the licensed directory.
    tx = db.get_transaction()
    if (settings.provider_mode == "live" and not settings.market_data_url and not target.sector
            and tx and tx.origin is SessionTransactionOrigin.AUTOBEGIN
            and not (db.dirty or db.new or db.deleted) and "\x00" not in sector):
        db.execute(update(Instrument).where(
            Instrument.id == target.id, Instrument.sector.is_(None)
        ).values(sector=sector))
    preferred = PEERS.get(request.instrument.provider_symbol)
    # The named comparison and sector medians share one bounded set of lookups.
    candidates = db.scalars(
        select(Instrument)
        .where(
            or_(
                Instrument.sector == sector,
                (Instrument.provider_symbol == preferred) & Instrument.sector.is_(None),
            ),
            Instrument.id != target.id,
            # An NSE and BSE listing for the same business cannot be its own peer.
            or_(Instrument.symbol != target.symbol, Instrument.market != target.market),
            Instrument.is_active.is_(True),
        )
        .order_by(
            (Instrument.provider_symbol == preferred).desc(),
            (Instrument.market == target.market).desc(),
            Instrument.symbol,
            Instrument.exchange,
        )
        .limit(2 if settings.provider_mode == "live" else 8)
    ).all()
    _release_catalog_read(db, settings)

    rows: list[PeerComparisonRow] = []
    benchmark_sources: list[Source] = []
    peer_sources_map: dict[tuple[str, str], list[Source]] = {}
    preferred_row = None

    for peer in candidates:
        try:
            years, cap, peer_sources = load_statements(
                instrument_ref(peer), request.as_of, settings
            )
        except ProviderThrottled:
            break
        except Exception:
            continue
        if result.fiscal_year_end is not None:
            comparable = [
                end
                for end in years
                if end <= request.as_of and abs((end - result.fiscal_year_end).days) <= 93
            ]
            if not comparable:
                continue
            end = min(comparable, key=lambda day: abs((day - result.fiscal_year_end).days))
        else:
            comparable = [end for end in years if end <= request.as_of]
            if not comparable:
                continue
            end = max(comparable)

        prior_ends = sorted((d for d in years if d <= end), reverse=True)
        previous = next((d for d in prior_ends if 330 <= (end - d).days <= 400), date.min)
        peer_ratios, _ = annual_ratios(years[end], years.get(previous, {}), cap)
        if not peer_ratios:
            continue

        row = PeerComparisonRow(
            symbol=peer.symbol,
            name=peer.name,
            exchange=peer.exchange.value,
            market=peer.market.value,
            fiscal_year_end=end,
            net_margin=peer_ratios.get("net_margin"),
            revenue_growth=peer_ratios.get(
                "revenue_growth", peer_ratios.get("operating_revenue_growth")
            ),
            roe=peer_ratios.get("roe"),
            debt_to_equity=peer_ratios.get(
                "debt_to_equity", peer_ratios.get("long_term_borrowings_to_equity")
            ),
            price_to_annual_earnings=peer_ratios.get("price_to_annual_earnings"),
            price_to_book=peer_ratios.get("price_to_book"),
        )
        rows.append(row)
        if peer.provider_symbol == preferred:
            preferred_row = row
        peer_sources_map[(row.symbol, row.exchange)] = peer_sources
        for source in peer_sources:
            if source not in benchmark_sources:
                benchmark_sources.append(source)

    result.sector_benchmark = SectorBenchmark(
        sector=sector,
        peer_count=len(rows),
        median_net_margin=_median([r.net_margin for r in rows]),
        median_revenue_growth=_median([r.revenue_growth for r in rows]),
        median_roe=_median([r.roe for r in rows]),
        median_debt_to_equity=_median([r.debt_to_equity for r in rows]),
        median_pe=_median([r.price_to_annual_earnings for r in rows]),
        median_pb=_median([r.price_to_book for r in rows]),
        peers=rows,
        sources=benchmark_sources,
    )

    if "net_margin" not in result.ratios:
        return
    comparison = preferred_row
    if not preferred:
        comparison = min(
            (row for row in rows if row.net_margin is not None),
            key=lambda row: (
                row.market != target.market.value,
                abs((row.fiscal_year_end - result.fiscal_year_end).days),
                row.symbol,
            ),
            default=None,
        )
    if comparison is None or comparison.net_margin is None:
        if preferred:
            result.limitations.append(
                f"No comparable annual margin available for peer {preferred}."
            )
        return
    result.peer_symbol = comparison.symbol
    result.peer_margin = comparison.net_margin
    result.findings.append(
        f"Annual net margin was {result.ratios['net_margin']:.1%} "
        f"({result.fiscal_year_end}) versus {comparison.net_margin:.1%} "
        f"for {comparison.symbol} ({comparison.fiscal_year_end})."
    )
    for source in peer_sources_map[(comparison.symbol, comparison.exchange)]:
        if source not in result.sources:
            result.sources.append(source)


def analyze(
    request: AnalysisInput,
    settings: Settings,
    db: Session | None = None,
    *,
    raise_transient: bool = False,
) -> FundamentalResult:
    result = FundamentalResult(
        agent="fundamental",
        request=request,
        status="unavailable",
        findings=[],
        sources=[],
        limitations=["No statements"],
        ratios={},
    )
    if db is not None:
        _release_catalog_read(db, settings)
    try:
        years, cap, sources = load_statements(request.instrument, request.as_of, settings)
    except ProviderThrottled:
        result.limitations = ["The statements provider is busy. Please try again later."]
        return result
    except Exception as exc:
        if (
            raise_transient
            and settings.provider_mode == "live"
            and isinstance(exc, (OSError, ProviderUnavailableError))
        ):
            raise ProviderUnavailableError("Financial statement retrieval failed") from exc
        result.limitations = ["Annual statements unavailable or incomplete for this listing."]
        return result
    ends = sorted((end for end in years if end <= request.as_of), reverse=True)
    if not ends:
        return result
    end = ends[0]
    result.fiscal_year_end = end
    previous = next((d for d in ends if 330 <= (end - d).days <= 400), date.min)
    result.ratios, result.limitations = annual_ratios(years[end], years.get(previous, {}), cap)
    result.sources = sources
    currency = sources[0].currency or request.instrument.currency
    if currency != request.instrument.currency:
        result.limitations.append(
            f"Statements use {currency} and the listing trades in {request.instrument.currency}. "
            "Valuation multiples require a common currency."
        )
    current_income = years[end].get("income")
    prior_income = years.get(previous, {}).get("income")
    if current_income is not None and prior_income is not None:
        result.findings.append(
            f"Annual net income moved from {prior_income:,.0f} {currency} "
            f"({previous}) to {current_income:,.0f} ({end})."
        )
    else:
        result.limitations.append("Two comparable years of net income are required for comparison.")
    if "revenue_growth" in result.ratios:
        result.findings.append(f"Annual revenue growth was {result.ratios['revenue_growth']:.1%}.")
    elif "operating_revenue_growth" in result.ratios:
        growth = result.ratios["operating_revenue_growth"]
        result.findings.append(f"Annual operating revenue growth was {growth:.1%}.")
    if (request.as_of - end).days > 548:
        result.limitations.append(f"Latest financial year ended over 18 months ago ({end}).")
    if db is not None and result.ratios:
        compute_sector_benchmark(db, request, result, settings, getattr(years, "sector", None))
    result.status = "partial" if result.limitations else "success"
    if not result.ratios:
        result.status = "unavailable"
    return result
