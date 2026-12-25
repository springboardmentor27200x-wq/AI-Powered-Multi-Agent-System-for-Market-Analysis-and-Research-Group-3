import json
from datetime import date, timedelta

import pytest

from app import cli
from app.schemas.instruments import PriceBarOut
from app.services.technical import indicator_series
from tests.conftest import instrument_id


def series(values):
    bars = [
        PriceBarOut(
            date=date(2025, 1, 1) + timedelta(days=i),
            open=80,
            high=81,
            low=79,
            close=80,
            adj_close=value,
            volume=1,
            is_adjusted=False,
        )
        for i, value in enumerate(values)
    ]
    return indicator_series(bars)


def test_linear_reference_and_warmup():
    points, missing = series(range(1, 42))
    assert missing == 0
    assert points[18].ema is None and points[18].sma is None
    assert points[19].ema == points[19].sma == 10.5
    assert points[-1].ema == points[-1].sma == 31.5
    assert points[13].rsi is None and points[14].rsi == 100
    assert points[24].macd is None and points[25].macd == 7
    assert points[32].macd_signal is None and points[33].macd_signal == 7
    assert points[-1].macd_histogram == 0


def test_wilder_mixed_returns():
    # Seven rises of two and seven falls of one. Then one more loss.
    closes = [100]
    for delta in [2, -1] * 7 + [-1]:
        closes.append(closes[-1] + delta)
    points, _ = series(closes)
    assert points[14].rsi == pytest.approx(100 * 14 / 21)
    assert points[15].rsi == pytest.approx(100 * 182 / (182 + 105))


def test_gap_restarts_and_flat_series_is_neutral():
    points, missing = series([45] * 35 + [None] + [45] * 15)
    assert missing == 1
    assert points[35].rsi is None and points[49].rsi is None
    assert points[50].rsi == 50 and points[50].sma is None
    assert series([]) == ([], 0)


@pytest.mark.parametrize(("symbol", "exchange"), [("AAPL", "NASDAQ"), ("RELIANCE", "NSE")])
def test_api_and_cli_agree(auth_client, seeded, capsys, symbol, exchange):
    iid = instrument_id(seeded, symbol, exchange)
    url = f"/api/instruments/{iid}/indicators"
    response = auth_client.get(url, params={"period": "1Y"})
    assert response.status_code == 200
    assert cli.main(["technical", symbol, "--exchange", exchange, "--period", "1Y"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body["indicators"] == response.json()["indicators"]
    assert body["status"] == "success" and body["price_basis"] == "adjusted_close"
    assert body["indicators"][-1]["macd_signal"] is not None


def test_indicator_endpoint_auth_and_validation(client, auth_client, seeded):
    iid = instrument_id(seeded, "RELIANCE")
    url = f"/api/instruments/{iid}/indicators"
    assert auth_client.get(url, params={"period": "7D"}).status_code == 422
    assert auth_client.get("/api/instruments/999999/indicators").status_code == 404
    client.cookies.clear()
    assert client.get(url).status_code == 401
