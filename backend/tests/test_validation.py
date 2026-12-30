import numpy as np
import pandas as pd

from app.services.validation import validate_ohlcv


def make_df(n=10, start="2024-01-01"):
    idx = pd.bdate_range(start, periods=n)
    close = np.linspace(100, 110, n)
    return pd.DataFrame({"Open": close - 0.5, "High": close + 1, "Low": close - 1,
                         "Close": close, "Volume": np.full(n, 1000.0)}, index=idx)


def test_clean_data_passes_untouched():
    res = validate_ohlcv(make_df())
    assert res.usable and res.rows_in == res.rows_out == 10
    assert not [i for i in res.issues if i.severity in ("error", "warning")]


def test_empty_frame_is_error():
    res = validate_ohlcv(pd.DataFrame())
    assert not res.usable and res.has("no_data")


def test_missing_columns():
    res = validate_ohlcv(make_df().drop(columns=["Volume"]))
    assert res.has("missing_columns") and not res.usable


def test_duplicate_dates_keep_last():
    df = make_df()
    dup = df.iloc[[3]].copy()
    dup["Close"] = 105.0
    dup["High"] = 106.0
    res = validate_ohlcv(pd.concat([df, dup]))
    assert res.has("duplicate_dates")
    assert res.rows_out == 10
    assert res.data.loc[df.index[3], "Close"] == 105.0


def test_missing_prices_rows_removed():
    df = make_df()
    df.iloc[2, df.columns.get_loc("Close")] = np.nan
    res = validate_ohlcv(df)
    assert res.has("missing_prices") and res.rows_out == 9


def test_missing_volume_filled_with_zero():
    df = make_df()
    df.iloc[4, df.columns.get_loc("Volume")] = np.nan
    res = validate_ohlcv(df)
    assert res.has("missing_volume") and res.rows_out == 10
    assert res.data["Volume"].iloc[4] == 0


def test_high_below_close_removed():
    df = make_df()
    df.iloc[5, df.columns.get_loc("High")] = df["Close"].iloc[5] - 5
    res = validate_ohlcv(df)
    assert res.has("ohlc_inconsistent") and res.rows_out == 9


def test_negative_and_zero_prices_removed():
    df = make_df()
    df.iloc[1, df.columns.get_loc("Low")] = -1
    df.iloc[6, df.columns.get_loc("Open")] = 0
    res = validate_ohlcv(df)
    assert res.has("non_positive_price") and res.rows_out == 8


def test_negative_volume_removed():
    df = make_df()
    df.iloc[7, df.columns.get_loc("Volume")] = -5
    res = validate_ohlcv(df)
    assert res.has("negative_volume") and res.rows_out == 9


def test_unsorted_is_sorted():
    res = validate_ohlcv(make_df().iloc[::-1])
    assert res.has("unsorted") and res.data.index.is_monotonic_increasing


def test_extreme_move_flagged_but_kept():
    df = make_df()
    for c in ["Open", "High", "Low", "Close"]:
        df.iloc[5:, df.columns.get_loc(c)] *= 2  # e.g. an unadjusted split
    res = validate_ohlcv(df)
    assert res.has("extreme_move") and res.rows_out == 10


def test_date_gap_info_daily_only():
    df = make_df(20)
    df = df.drop(df.index[8:14])
    assert validate_ohlcv(df, "1d").has("date_gap")
    assert not validate_ohlcv(df, "1wk").has("date_gap")


def test_timezone_aware_index_is_normalised():
    df = make_df()
    df.index = df.index.tz_localize("Asia/Kolkata") + pd.Timedelta(hours=9)
    res = validate_ohlcv(df)
    assert res.data.index.tz is None and res.rows_out == 10
    assert (res.data.index == res.data.index.normalize()).all()


def test_too_few_rows_unusable():
    res = validate_ohlcv(make_df(1))
    assert not res.usable and res.has("insufficient_data")
