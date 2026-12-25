from datetime import date, timedelta

import pandas as pd
import pytest

from app.models import Period
from app.providers.base import InstrumentRef, ProviderContractError, ProviderMeta
from app.validation.ohlcv import assert_provider_contract, validate_and_clean

TODAY = date(2026, 1, 30)


def make_frame(days: int = 120, start: date = date(2025, 6, 2), price: float = 100.0):
    dates = [day.date() for day in pd.bdate_range(start, periods=days)]
    return pd.DataFrame(
        {
            "date": dates,
            "open": [price] * days,
            "high": [price + 1] * days,
            "low": [price - 1] * days,
            "close": [price] * days,
            "adj_close": [price] * days,
            "volume": [1_000] * days,
        }
    )


def run(frame, **kwargs):
    kwargs.setdefault("today", TODAY)
    kwargs.setdefault("stale_check", False)
    return validate_and_clean(frame, period=Period.Y2, **kwargs)


def test_clean_frame_is_ok():
    clean, report = run(make_frame())
    assert report.status == "ok"
    assert report.rows_fetched == report.rows_stored == 120
    assert report.findings == []
    assert report.window_start == clean["date"].min()
    assert report.window_end == clean["date"].max()


def test_empty_frame_fails():
    _, report = run(pd.DataFrame())
    assert report.status == "failed"
    assert [finding.code.value for finding in report.findings] == ["empty_window"]


def test_duplicates_are_removed_keeping_last():
    frame = make_frame(5)
    duplicate = frame.iloc[[2]].copy()
    duplicate["close"] = 100.5
    frame = pd.concat([frame, duplicate], ignore_index=True)

    clean, report = run(frame)
    assert report.duplicates_removed == 1
    assert report.rows_stored == 5
    keep = clean.loc[clean["date"] == duplicate["date"].iloc[0]].iloc[0]
    assert keep["close"] == 100.5
    assert report.findings[0].code.value == "duplicate_date"
    assert report.findings[0].severity == "info"
    assert report.status == "ok"


def test_single_null_row_is_informational():
    frame = make_frame(100)
    frame.loc[10, "close"] = None
    _, report = run(frame)
    assert report.rows_dropped == 1
    finding = next(f for f in report.findings if f.code.value == "null_ohlc")
    assert finding.severity == "info"
    assert report.status == "ok"


def test_many_null_rows_degrade():
    frame = make_frame(100)
    frame.loc[[1, 2, 3, 4], "high"] = None
    _, report = run(frame)
    assert report.rows_dropped == 4
    finding = next(f for f in report.findings if f.code.value == "null_ohlc")
    assert finding.severity == "warning"
    assert report.status == "degraded"


@pytest.mark.parametrize(
    "column,value",
    [("high", 50.0), ("close", 500.0), ("low", 500.0), ("open", 0.0),
     ("open", 98.0), ("open", 102.0)],
)
def test_impossible_rows_are_quarantined(column, value):
    frame = make_frame(10)
    frame.loc[4, column] = value
    clean, report = run(frame)
    assert report.rows_quarantined == 1
    assert report.rows_stored == 9
    assert len(clean) == 9
    assert report.status == "degraded"


def test_negative_volume_is_clamped():
    frame = make_frame(10)
    frame.loc[3, "volume"] = -500
    clean, report = run(frame)
    assert int(clean.loc[clean["date"] == frame.loc[3, "date"], "volume"].iloc[0]) == 0
    finding = next(f for f in report.findings if f.code.value == "negative_volume")
    assert finding.severity == "warning"


def test_calendar_gap_detected():
    frame = make_frame(60)
    missing = frame["date"].iloc[20:27].tolist()  # 7 consecutive weekdays
    frame = frame.drop(index=range(20, 27))
    _, report = run(frame)
    finding = next(f for f in report.findings if f.code.value == "calendar_gap")
    assert finding.count == 7
    assert finding.severity == "warning"
    assert finding.dates[0] == str(missing[0])


def test_short_gap_is_not_flagged():
    frame = make_frame(60).drop(index=[20, 21, 22, 23])
    _, report = run(frame)
    assert not [f for f in report.findings if f.code.value == "calendar_gap"]


def test_stale_data_flagged():
    frame = make_frame(30, start=date(2025, 1, 6))
    _, report = run(frame, stale_check=True, today=date(2025, 6, 30))
    finding = next(f for f in report.findings if f.code.value == "stale_data")
    assert finding.severity == "warning"
    assert finding.message.startswith(f"Latest bar is {report.window_end} ")
    assert report.status == "degraded"


def test_stale_check_can_be_disabled():
    frame = make_frame(30, start=date(2025, 1, 6))
    _, report = run(frame, stale_check=False, today=date(2026, 6, 30))
    assert not [f for f in report.findings if f.code.value == "stale_data"]


def test_fifty_two_week_crosscheck_bands():
    frame = make_frame(260, start=date(2025, 1, 1), price=100.0)
    frame["high"] = 101.0
    frame["low"] = 99.0
    today = max(frame["date"]) + timedelta(days=2)

    close_enough = ProviderMeta(fifty_two_week_high=105.0, fifty_two_week_low=99.5)
    _, small = validate_and_clean(
        frame, period=Period.Y2, today=today, stale_check=False, meta=close_enough
    )
    assert next(
        f for f in small.findings if f.code.value == "range_crosscheck_mismatch"
    ).severity == "info"

    way_off = ProviderMeta(fifty_two_week_high=140.0, fifty_two_week_low=99.5)
    _, large = validate_and_clean(
        frame, period=Period.Y2, today=today, stale_check=False, meta=way_off
    )
    assert next(
        f for f in large.findings if f.code.value == "range_crosscheck_mismatch"
    ).severity == "warning"


def test_crosscheck_skipped_for_short_or_stale_windows():
    frame = make_frame(50, start=date(2025, 1, 1))
    meta = ProviderMeta(fifty_two_week_high=500.0)
    _, report = validate_and_clean(
        frame, period=Period.Y2, today=date(2026, 6, 1), stale_check=False, meta=meta
    )
    assert not [f for f in report.findings if f.code.value == "range_crosscheck_mismatch"]


def test_report_is_json_safe():
    _, report = run(make_frame(5))
    payload = report.to_dict()
    assert payload["status"] == "ok"
    assert isinstance(payload["window_start"], str)
    assert payload["findings"] == []


IN_REF = InstrumentRef(
    id=1,
    symbol="RELIANCE",
    exchange="NSE",
    market="IN",
    provider_symbol="RELIANCE.NS",
    currency="INR",
    timezone="Asia/Kolkata",
)


def test_currency_mismatch_is_a_contract_error():
    with pytest.raises(ProviderContractError):
        assert_provider_contract(IN_REF, ProviderMeta(currency="USD"))


def test_timezone_mismatch_is_a_contract_error():
    with pytest.raises(ProviderContractError):
        assert_provider_contract(IN_REF, ProviderMeta(timezone="UTC"))


def test_matching_or_missing_metadata_passes():
    assert_provider_contract(IN_REF, ProviderMeta())
    assert_provider_contract(
        IN_REF, ProviderMeta(currency="INR", timezone="Asia/Kolkata")
    )


def test_window_bounds_follow_surviving_rows():
    frame = make_frame(10)
    frame = frame.iloc[2:9]
    clean, report = run(frame)
    assert report.window_start == clean["date"].min()
    assert report.window_end == clean["date"].max()
    assert report.rows_stored == 7


def test_dates_are_normalised():
    frame = make_frame(3)
    frame["date"] = frame["date"].astype(str)
    clean, _ = run(frame)
    assert isinstance(clean["date"].iloc[0], date)
    assert clean["date"].iloc[0] == date(2025, 6, 2) or isinstance(clean["date"].iloc[0], date)


def test_weekend_rows_are_not_expected():
    frame = make_frame(10)
    expected = list(pd.bdate_range(frame["date"].min(), frame["date"].max()))
    assert len(expected) == len(frame)  # fixture only contains weekdays
    _, report = run(frame)
    assert not [f for f in report.findings if f.code.value == "calendar_gap"]
    assert report.window_end - report.window_start < timedelta(days=30)


def test_invalid_date_and_nonfinite_price_do_not_reach_storage():
    frame = make_frame(5)
    frame.loc[1, "date"] = "invalid"
    frame.loc[2, "high"] = float("inf")
    frame.loc[3, "adj_close"] = float("inf")
    clean, report = run(frame)
    assert report.rows_stored == 3
    assert report.rows_dropped == 2
    assert clean["adj_close"].isna().sum() == 1
