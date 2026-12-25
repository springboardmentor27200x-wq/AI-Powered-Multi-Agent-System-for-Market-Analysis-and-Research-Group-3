"""Keep instrument IDs stable across catalogue updates and concurrent search requests."""

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Instrument, Market
from app.providers.base import ProviderUnavailableError
from app.providers.listings import directories, discover
from app.providers.snapshot_cache import SnapshotCache
from app.schemas.instruments import InstrumentSearchResponse
from app.services.ingestion import summary_of
from app.services.rate_limit import limit_market_request

# Cache only public listing metadata. Sessions, ownership and preferences stay per request.
_matches = SnapshotCache[str](ttl=30, size=2048, concurrency=64)


def save_listings(db: Session, rows: list[dict], directory: str | None = None) -> None:
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    unique = {row["provider_symbol"]: row for row in rows}
    # Consistent ordering keeps overlapping imports from locking in opposite order.
    ordered = [dict(unique[key], directory=directory) for key in sorted(unique)]
    for start in range(0, len(ordered), 75):
        stmt = insert(Instrument).values(ordered[start : start + 75])
        if directory:
            stmt = stmt.on_conflict_do_update(
                index_elements=[Instrument.provider_symbol],
                set_={
                    "name": stmt.excluded.name,
                    "sector": func.coalesce(stmt.excluded.sector, Instrument.sector),
                    "exchange": stmt.excluded.exchange,
                    "directory": directory,
                    "is_active": True,
                },
            )
        else:
            stmt = stmt.on_conflict_do_nothing()
        db.execute(stmt)
    db.commit()


def sync_catalog(db: Session, settings: Settings) -> dict[str, int]:
    counts = {}
    for source, rows in directories(settings):
        existing = dict(
            db.execute(
                select(Instrument.provider_symbol, Instrument.id).where(
                    Instrument.directory == source, Instrument.is_active.is_(True)
                )
            ).all()
        )
        current = {row["provider_symbol"] for row in rows}
        # A failed or suspiciously short file must never retire a healthy directory.
        if not rows or len(current) < 0.8 * len(existing):
            db.rollback()
            counts[source] = 0
            continue
        removed = [existing[key] for key in existing.keys() - current]
        for start in range(0, len(removed), 500):
            db.execute(
                update(Instrument)
                .where(Instrument.id.in_(removed[start : start + 500]))
                .values(is_active=False)
            )
        save_listings(db, rows, source)
        counts[source] = len(current)
    return counts


def search(
    db: Session,
    settings: Settings,
    term: str,
    market: Market | None,
    preferred: Market,
    limit: int,
    user_id: int,
) -> InstrumentSearchResponse:
    folded = term.upper()
    exact = or_(Instrument.symbol == folded, Instrument.provider_symbol == folded)
    market_rank = case((Instrument.market == preferred, 0), else_=1)
    # Literal patterns avoid treating underscores or percent signs as wildcards.
    match = or_(
        Instrument.symbol.contains(folded, autoescape=True),
        Instrument.provider_symbol.contains(folded, autoescape=True),
        func.upper(Instrument.name).contains(folded, autoescape=True),
    )
    rank = case(
        (exact, 0),
        (Instrument.symbol.startswith(folded, autoescape=True), 1),
        (func.upper(Instrument.name).startswith(folded, autoescape=True), 2),
        else_=3,
    )
    base = select(Instrument, func.count().over()).where(Instrument.is_active.is_(True))
    if market:
        base = base.where(Instrument.market == market)

    def query(condition):
        return db.execute(
            base.where(condition)
            .order_by(rank, market_rank, Instrument.symbol, Instrument.exchange.desc())
            .limit(limit)
        ).all()

    def local():
        results = query(match)
        return InstrumentSearchResponse(
            items=[summary_of(item) for item, _ in results],
            total=results[0][1] if results else 0,
        ).model_dump_json()

    if settings.environment == "test":
        payload = local()
    else:
        key = (db.get_bind(), folded, market, preferred, limit)
        payload = _matches.get(key, local)
    response = InstrumentSearchResponse.model_validate_json(payload)
    if not response.items and settings.provider_mode == "live":
        limit_market_request(db, user_id, settings)
        try:
            new = discover(settings, term)
        except ProviderUnavailableError:
            response.provider_unavailable = True
        else:
            if new:
                save_listings(db, new)
                results = query(Instrument.provider_symbol.in_([i["provider_symbol"] for i in new]))
                response.items = [summary_of(item) for item, _ in results]
                response.total = results[0][1] if results else 0
    return response
