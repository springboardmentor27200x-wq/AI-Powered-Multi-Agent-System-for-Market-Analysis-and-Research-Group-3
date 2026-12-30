"""OHLCV data validation.

Checks missing values, duplicate dates, and inconsistent data (Milestone 1).
Pure pandas: no web or database dependencies, so it is easy to unit test.

Severity levels:
  error   - rows were removed because they cannot be trusted
  warning - suspicious data kept in the result, flagged for review
  info    - harmless observation (e.g. re-sorted, zero-volume days)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

PRICE_COLS = ["Open", "High", "Low", "Close"]
REQUIRED_COLS = PRICE_COLS + ["Volume"]
MAX_BAR_MOVE = 0.40  # close-to-close move that gets flagged
MAX_GAP_DAYS = 7  # calendar days between daily bars that gets flagged
PRICE_TOLERANCE = 1e-6  # relative tolerance for High/Low consistency checks
MIN_ROWS = 2


@dataclass
class Issue:
    code: str
    severity: str
    message: str
    count: int = 1
    sample_dates: list[str] = field(default_factory=list)


@dataclass
class ValidationResult:
    data: pd.DataFrame
    issues: list[Issue]
    rows_in: int
    rows_out: int

    @property
    def usable(self) -> bool:
        return self.rows_out >= MIN_ROWS

    def has(self, code: str) -> bool:
        return any(i.code == code for i in self.issues)


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=REQUIRED_COLS, index=pd.DatetimeIndex([], name="Date"))


def _sample(index: pd.Index, limit: int = 5) -> list[str]:
    out = []
    for d in list(index[:limit]):
        out.append(d.strftime("%Y-%m-%d") if not pd.isna(d) else "unknown")
    return out


def _drop(out: pd.DataFrame, mask, issues: list[Issue], code: str, severity: str, msg: str):
    m = np.asarray(mask, dtype=bool)
    n = int(m.sum())
    if n:
        issues.append(Issue(code, severity, msg.format(n=n), n, _sample(out.index[m])))
        return out[~m]
    return out


def validate_ohlcv(df: pd.DataFrame | None, interval: str = "1d") -> ValidationResult:
    """Clean an OHLCV frame (DatetimeIndex + Open/High/Low/Close/Volume)."""
    if df is None or len(df) == 0:
        return ValidationResult(
            _empty(), [Issue("no_data", "error", "The provider returned no rows.", 0)], 0, 0
        )

    rows_in = len(df)
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        issue = Issue(
            "missing_columns", "error", f"Missing columns: {', '.join(missing)}.", len(missing)
        )
        return ValidationResult(_empty(), [issue], rows_in, 0)

    issues: list[Issue] = []
    out = df[REQUIRED_COLS].copy()

    # Normalise the index to timezone-naive calendar dates.
    idx = pd.DatetimeIndex(pd.to_datetime(out.index, errors="coerce"))
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    out.index = idx.normalize().rename("Date")

    out = _drop(out, out.index.isna(), issues, "invalid_dates", "error",
                "Removed {n} rows with unreadable dates.")

    out = out.apply(pd.to_numeric, errors="coerce")

    out = _drop(out, out[PRICE_COLS].isna().any(axis=1), issues, "missing_prices", "warning",
                "Removed {n} rows with missing Open/High/Low/Close values.")

    vol_missing = out["Volume"].isna()
    if vol_missing.any():
        n = int(vol_missing.sum())
        issues.append(Issue("missing_volume", "warning",
                            f"{n} rows had no volume; set to 0.", n, _sample(out.index[vol_missing.to_numpy()])))
        out["Volume"] = out["Volume"].fillna(0)

    out = _drop(out, out.index.duplicated(keep="last"), issues, "duplicate_dates", "warning",
                "Removed {n} duplicate dates (kept the last entry for each).")

    if not out.index.is_monotonic_increasing:
        out = out.sort_index()
        issues.append(Issue("unsorted", "info", "Rows were out of order and have been sorted by date.", 1))

    out = _drop(out, (out[PRICE_COLS] <= 0).any(axis=1), issues, "non_positive_price", "error",
                "Removed {n} rows with zero or negative prices.")

    tol = out["Close"].abs() * PRICE_TOLERANCE
    high_bad = out["High"] < out[["Open", "Close", "Low"]].max(axis=1) - tol
    low_bad = out["Low"] > out[["Open", "Close", "High"]].min(axis=1) + tol
    out = _drop(out, high_bad | low_bad, issues, "ohlc_inconsistent", "error",
                "Removed {n} rows where High/Low do not bracket Open and Close.")

    out = _drop(out, out["Volume"] < 0, issues, "negative_volume", "error",
                "Removed {n} rows with negative volume.")

    zero_vol = out["Volume"] == 0
    if zero_vol.any():
        n = int(zero_vol.sum())
        issues.append(Issue("zero_volume", "info", f"{n} bar{'s' if n != 1 else ''} {'have' if n != 1 else 'has'} zero volume.", n,
                            _sample(out.index[zero_vol.to_numpy()])))

    if len(out) > 1:
        big = (out["Close"].pct_change().abs() > MAX_BAR_MOVE).fillna(False)
        if big.any():
            n = int(big.sum())
            issues.append(Issue(
                "extreme_move", "warning",
                f"{n} bars moved more than {int(MAX_BAR_MOVE * 100)}% close-to-close. "
                "Could be a split, bonus issue, or bad tick; kept in the data.",
                n, _sample(out.index[big.to_numpy()])))

        if interval == "1d":
            gap_days = out.index.to_series().diff().dt.days
            gaps = (gap_days > MAX_GAP_DAYS).fillna(False)
            if gaps.any():
                n = int(gaps.sum())
                issues.append(Issue(
                    "date_gap", "info",
                    f"{n} gaps longer than {MAX_GAP_DAYS} days between daily bars "
                    "(holidays, suspension, or missing data).",
                    n, _sample(out.index[gaps.to_numpy()])))

    if len(out) < MIN_ROWS:
        issues.append(Issue("insufficient_data", "error",
                            f"Only {len(out)} usable rows remain; at least {MIN_ROWS} are needed.", len(out)))

    return ValidationResult(out, issues, rows_in, len(out))
