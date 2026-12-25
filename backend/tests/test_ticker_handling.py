import pytest
from backend.app.services.stock_search import StockSearchService


@pytest.fixture
def search_service():
    return StockSearchService()


def test_format_provider_symbol_nse(search_service):
    sym = search_service.format_provider_symbol("RELIANCE", "NSE")
    assert sym == "RELIANCE.NS"


def test_format_provider_symbol_bse(search_service):
    sym = search_service.format_provider_symbol("RELIANCE", "BSE", bse_code="500325")
    assert sym == "500325.BO"


def test_search_by_ticker(search_service):
    results = search_service.search("RELIANCE")
    assert len(results) > 0
    top = results[0]
    assert top.ticker == "RELIANCE"
    assert "Reliance Industries" in top.name


def test_search_by_company_name(search_service):
    results = search_service.search("Tata Consultancy")
    assert len(results) > 0
    tickers = [r.ticker for r in results]
    assert "TCS" in tickers


def test_search_with_exchange_filter(search_service):
    results_nse = search_service.search("INFY", exchange="NSE")
    assert all(r.exchange == "NSE" for r in results_nse)

    results_bse = search_service.search("INFY", exchange="BSE")
    assert all(r.exchange == "BSE" for r in results_bse)


def test_search_empty_query(search_service):
    results = search_service.search("")
    assert results == []


def test_search_non_existent_ticker(search_service):
    results = search_service.search("XYZ_NOT_EXISTING_TICKER_999")
    assert len(results) == 0
