"""Recorded provider: replays committed CSV fixtures with no network access."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from app.models import Period
from app.providers.base import (
    PRICE_COLUMNS,
    YF_PERIOD,
    InstrumentRef,
    MissingPriceFixture,
    ProviderMeta,
    ProviderUnavailableError,
)

META_FILENAME = "_meta.json"


class RecordedProvider:
    name = "recorded"

    def __init__(self, fixtures_dir: Path) -> None:
        self.fixtures_dir = Path(fixtures_dir)

    def fixture_path(self, provider_symbol: str) -> Path:
        return self.fixtures_dir / f"{provider_symbol}.csv"

    def _meta_for(self, provider_symbol: str) -> dict:
        meta_path = self.fixtures_dir / META_FILENAME
        if not meta_path.exists():
            return {}
        payload = json.loads(meta_path.read_text())
        return payload.get(provider_symbol, {})

    def fetch_daily(self, ref: InstrumentRef, period: Period) -> tuple[pd.DataFrame, ProviderMeta]:
        path = self.fixture_path(ref.provider_symbol)
        if not path.exists():
            raise MissingPriceFixture(
                f"No recorded fixture for {ref.provider_symbol}. "
                f"Record one with: python -m app.cli record {ref.symbol} "
                f"--exchange {ref.exchange}"
            )

        frame = pd.read_csv(path)
        for column in PRICE_COLUMNS:
            if column not in frame.columns:
                raise ProviderUnavailableError(
                    f"Fixture {path.name} is missing column {column}"
                )
        frame["date"] = pd.to_datetime(frame["date"]).dt.date

        _, days = YF_PERIOD[period.value]
        last_date = max(frame["date"])
        cutoff = last_date - timedelta(days=days)
        window = frame.loc[frame["date"] >= cutoff].sort_values("date").reset_index(drop=True)

        meta = self._meta_for(ref.provider_symbol)
        return window[PRICE_COLUMNS], ProviderMeta(
            source=self.name,
            captured_at=datetime.fromisoformat(meta["captured_at"]) if meta.get("captured_at")
            else None,
            currency=meta.get("currency"),
            exchange=meta.get("exchange"),
            timezone=meta.get("timezone"),
            fifty_two_week_high=meta.get("fifty_two_week_high"),
            fifty_two_week_low=meta.get("fifty_two_week_low"),
            as_of=last_date,
        )


def write_fixture(
    fixtures_dir: Path,
    provider_symbol: str,
    frame: pd.DataFrame,
    meta: dict,
) -> tuple[Path, Path]:
    """Persist a fetched frame plus its metadata entry (used by the CLI)."""
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    csv_path = fixtures_dir / f"{provider_symbol}.csv"
    frame.to_csv(csv_path, index=False, columns=PRICE_COLUMNS)

    meta_path = fixtures_dir / META_FILENAME
    payload = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    payload[provider_symbol] = meta
    meta_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return csv_path, meta_path


def fixture_as_of(fixtures_dir: Path, provider_symbol: str) -> date | None:
    meta = RecordedProvider(fixtures_dir)._meta_for(provider_symbol)
    captured = meta.get("captured_at")
    if not captured:
        return None
    return date.fromisoformat(captured[:10])
