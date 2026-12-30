import pytest

from app.services.market_data import market_of, normalize_ticker


@pytest.mark.parametrize("sym,market,expected", [
    ("reliance", "NSE", "RELIANCE.NS"),
    ("RELIANCE.NS", "NSE", "RELIANCE.NS"),
    ("RELIANCE.NS", "BSE", "RELIANCE.BO"),
    ("500325", "BSE", "500325.BO"),
    ("aapl", "US", "AAPL"),
    ("M&M", "NSE", "M&M.NS"),
    ("BAJAJ-AUTO", "NSE", "BAJAJ-AUTO.NS"),
])
def test_normalize(sym, market, expected):
    assert normalize_ticker(sym, market) == expected


@pytest.mark.parametrize("sym,market", [("", "NSE"), ("a b", "US"), ("DROP;TABLE", "US"), ("X", "LSE")])
def test_normalize_rejects(sym, market):
    with pytest.raises(ValueError):
        normalize_ticker(sym, market)


def test_market_of():
    assert market_of("TCS.NS") == "NSE"
    assert market_of("TCS.BO") == "BSE"
    assert market_of("AAPL") == "US"
