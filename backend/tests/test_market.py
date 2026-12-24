from unittest.mock import patch

import pandas as pd

from app.routes import market


def test_quote_from_grouped_yfinance_history():
    columns = pd.MultiIndex.from_product([["^NSEI"], ["Close"]])
    history = pd.DataFrame([[100.0], [105.0]], index=pd.to_datetime(["2026-12-17", "2026-12-18"]), columns=columns)

    assert market._quote_from_history(history, "^NSEI") == {
        "price": 105.0,
        "change": 5.0,
        "change_percent": 5.0,
        "as_of": "2026-12-18",
    }


def test_market_overview_keeps_indexes_when_equity_batch_fails():
    index_history = pd.DataFrame(
        [[100.0], [101.0]], index=pd.to_datetime(["2026-12-17", "2026-12-18"]),
        columns=pd.MultiIndex.from_product([["^NSEI"], ["Close"]]),
    )

    def download(tickers, **_kwargs):
        return index_history if "^NSEI" in tickers else pd.DataFrame()

    with patch.object(market.yf, "download", side_effect=download):
        result = market._fetch_overview()

    nifty = next(item for item in result["indexes"] if item["symbol"] == "^NSEI")
    sensex = next(item for item in result["indexes"] if item["symbol"] == "^BSESN")
    assert nifty["price"] == 101.0
    assert "price" not in sensex
    assert result["available"] is True


def test_market_overview_handles_all_provider_batches_failing():
    with patch.object(market.yf, "download", side_effect=TimeoutError):
        result = market._fetch_overview()

    assert result["available"] is False
    assert len(result["indexes"]) == len(market.INDEXES)
