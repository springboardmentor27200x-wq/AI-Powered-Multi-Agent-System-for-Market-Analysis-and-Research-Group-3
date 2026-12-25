"""OHLCV contract checks and validation/cleaning rules.

Rule order is fixed so results are reproducible:

1. empty window
2. duplicate dates (dedupe, keep last)
3. null OHLC/volume rows (drop)
4. impossible OHLC rows (quarantine)
5. negative volume (clamp)
6. calendar gaps
7. stale data
8. 52-week range cross-check
9. final status + window bounds
"""

from datetime import date, timedelta

import pandas as pd

from app.models import Period
from app.providers.base import (
    PRICE_COLUMNS,
    InstrumentRef,
    ProviderContractError,
    ProviderMeta,
    empty_price_frame,
)
from app.validation.models import DataQualityReport, FindingCode, QualityStatus, Severity

REQUIRED_COLUMNS = ["date", "open", "high", "low", "close", "volume"]
OHLC_COLUMNS = ["open", "high", "low", "close"]
STALE_WEEKDAYS = 2


def assert_provider_contract(instrument: InstrumentRef, meta: ProviderMeta) -> None:
    """Hard-fail on metadata that contradicts the registry (never ingest)."""
    if meta.currency and meta.currency != instrument.currency:
        raise ProviderContractError(
            f"currency mismatch for {instrument.provider_symbol}: "
            f"provider={meta.currency} registry={instrument.currency}"
        )
    if meta.timezone and meta.timezone != instrument.timezone:
        raise ProviderContractError(
            f"timezone mismatch for {instrument.provider_symbol}: "
            f"provider={meta.timezone} registry={instrument.timezone}"
        )


def _longest_missing_run(expected: list[date], present: set[date]) -> tuple[int, list[date]]:
    longest = 0
    run = 0
    run_dates: list[date] = []
    best_dates: list[date] = []
    for day in expected:
        if day in present:
            run = 0
            run_dates = []
            continue
        run += 1
        run_dates.append(day)
        if run > longest:
            longest = run
            best_dates = list(run_dates)
    return longest, best_dates


def validate_and_clean(
    bars: pd.DataFrame,
    *,
    period: Period,
    today: date | None = None,
    stale_check: bool = True,
    max_null_ratio: float = 0.01,
    gap_threshold_weekdays: int = 5,
    crosscheck_bars: int = 252,
    meta: ProviderMeta | None = None,
) -> tuple[pd.DataFrame, DataQualityReport]:
    del period  # part of the signature for callers; not needed by the rules
    report = DataQualityReport()

    if bars is None or len(bars) == 0:
        report.status = QualityStatus.FAILED.value
        report.add(
            FindingCode.EMPTY_WINDOW,
            Severity.ERROR,
            0,
            "Provider returned no rows for the requested window.",
        )
        return empty_price_frame(), report

    frame = bars.copy()
    for missing in [column for column in PRICE_COLUMNS if column not in frame.columns]:
        frame[missing] = None
    report.rows_fetched = len(frame)

    # 1. duplicate dates
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce").dt.date
    frame = frame.sort_values("date", kind="stable")
    before = len(frame)
    frame = frame.loc[frame["date"].isna() | ~frame["date"].duplicated(keep="last")]
    report.duplicates_removed = before - len(frame)
    if report.duplicates_removed:
        report.add(
            FindingCode.DUPLICATE_DATE,
            Severity.INFO,
            report.duplicates_removed,
            "Duplicate dates removed, keeping the most recent row.",
        )

    # 2. null OHLC / volume
    frame[REQUIRED_COLUMNS[1:]] = frame[REQUIRED_COLUMNS[1:]].apply(
        pd.to_numeric, errors="coerce"
    )
    frame[REQUIRED_COLUMNS[1:]] = frame[REQUIRED_COLUMNS[1:]].replace(
        [float("inf"), -float("inf")], float("nan")
    )
    frame["adj_close"] = pd.to_numeric(frame["adj_close"], errors="coerce").replace(
        [float("inf"), -float("inf")], float("nan")
    )
    null_mask = frame[REQUIRED_COLUMNS].isna().any(axis=1)
    null_count = int(null_mask.sum())
    if null_count:
        null_dates = frame.loc[null_mask, "date"].astype(str).tolist()
        ratio = null_count / max(before, 1)
        severity = Severity.WARNING if ratio > max_null_ratio else Severity.INFO
        report.rows_dropped += null_count
        report.add(
            FindingCode.NULL_OHLC,
            severity,
            null_count,
            f"Dropped {null_count} row(s) with invalid dates or missing OHLC or volume values.",
            tuple(null_dates),
        )
        frame = frame.loc[~null_mask]

    # 3. impossible OHLC rows are quarantined
    if len(frame):
        invalid_mask = (
            (frame["high"] < frame["low"])
            | ~frame["open"].between(frame["low"], frame["high"])
            | (frame["close"] > frame["high"])
            | (frame["close"] < frame["low"])
            | (frame[OHLC_COLUMNS] <= 0).any(axis=1)
        )
        invalid_count = int(invalid_mask.sum())
        if invalid_count:
            invalid_dates = frame.loc[invalid_mask, "date"].astype(str).tolist()
            report.rows_quarantined += invalid_count
            report.add(
                FindingCode.INVALID_OHLC,
                Severity.ERROR,
                invalid_count,
                "Quarantined rows with impossible OHLC values "
                "(high < low, open or close outside range, or non-positive prices).",
                tuple(invalid_dates),
            )
            frame = frame.loc[~invalid_mask]

    # 4. negative volume is clamped
    if len(frame):
        negative_mask = frame["volume"] < 0
        negative_count = int(negative_mask.sum())
        if negative_count:
            frame.loc[negative_mask, "volume"] = 0
            report.add(
                FindingCode.NEGATIVE_VOLUME,
                Severity.WARNING,
                negative_count,
                "Negative volume clamped to zero.",
                tuple(frame.loc[negative_mask, "date"].astype(str).tolist()),
            )

    # 5. calendar gaps (weekdays only; no exchange holiday calendar in Milestone 1)
    if len(frame):
        dates = list(frame["date"])
        expected = [day.date() for day in pd.bdate_range(min(dates), max(dates))]
        longest, missing_run = _longest_missing_run(expected, set(dates))
        if longest > gap_threshold_weekdays:
            report.add(
                FindingCode.CALENDAR_GAP,
                Severity.WARNING,
                longest,
                f"Longest run of missing weekdays is {longest} "
                f"(threshold {gap_threshold_weekdays}).",
                tuple(str(day) for day in missing_run),
            )

    # 6. staleness
    if stale_check and len(frame):
        reference = today or date.today()
        last_bar = max(frame["date"])
        if reference > last_bar + timedelta(days=1):
            missing = [
                day.date()
                for day in pd.bdate_range(last_bar + timedelta(days=1), reference)
            ]
            if len(missing) > STALE_WEEKDAYS:
                report.add(
                    FindingCode.STALE_DATA,
                    Severity.WARNING,
                    len(missing),
                    f"Latest bar is {last_bar} but today is {reference}.",
                    tuple(str(day) for day in missing),
                )

    # 7. 52-week range cross-check
    if len(frame) >= 200 and meta is not None:
        reference = today or date.today()
        last_bar = max(frame["date"])
        recently_updated = (reference - last_bar).days <= 7
        if recently_updated:
            window = frame.tail(crosscheck_bars)
            for label, expected_value, actual in (
                ("high", meta.fifty_two_week_high, float(window["high"].max())),
                ("low", meta.fifty_two_week_low, float(window["low"].min())),
            ):
                if expected_value is None or expected_value <= 0:
                    continue
                deviation = abs(actual - expected_value) / expected_value
                if deviation > 0.05:
                    report.add(
                        FindingCode.RANGE_CROSSCHECK_MISMATCH,
                        Severity.WARNING,
                        1,
                        f"52-week {label} mismatch: provider={expected_value:.2f} "
                        f"bars={actual:.2f} ({deviation:.1%} deviation).",
                    )
                elif deviation > 0.02:
                    report.add(
                        FindingCode.RANGE_CROSSCHECK_MISMATCH,
                        Severity.INFO,
                        1,
                        f"52-week {label} differs slightly: provider={expected_value:.2f} "
                        f"bars={actual:.2f} ({deviation:.1%} deviation).",
                    )

    # 8. status + window bounds
    frame = frame.reset_index(drop=True)
    frame["volume"] = frame["volume"].astype("int64")
    report.rows_stored = len(frame)
    if report.rows_stored == 0:
        report.status = QualityStatus.FAILED.value
    elif any(
        finding.severity in (Severity.WARNING, Severity.ERROR) for finding in report.findings
    ):
        report.status = QualityStatus.DEGRADED.value
    else:
        report.status = QualityStatus.OK.value
    if report.rows_stored:
        report.window_start = min(frame["date"])
        report.window_end = max(frame["date"])
    return frame[PRICE_COLUMNS], report
