from app.services.stock_service import search_stocks


def test_search_by_company_name():
    results = search_stocks("Reliance")

    assert len(results) == 1
    assert results[0]["ticker"] == "RELIANCE.NS"


def test_search_by_ticker():
    results = search_stocks("TCS")

    assert len(results) == 1
    assert results[0]["company"] == "Tata Consultancy Services"


def test_search_partial_company_name():
    results = search_stocks("Bank")

    assert len(results) == 4


def test_search_case_insensitive():
    assert search_stocks("infosys") == search_stocks("INFOSYS")


def test_search_empty_query():
    results = search_stocks("")

    assert len(results) == 10


def test_search_invalid_query():
    results = search_stocks("XYZ123")

    assert results == []


def test_search_removes_extra_spaces():
    assert search_stocks("  TCS  ") == search_stocks("TCS")
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_search_api_by_company_name():
    response = client.get(
        "/api/stocks/search",
        params={"query": "Reliance"}
    )

    assert response.status_code == 200
    assert response.json()["results"][0]["ticker"] == "RELIANCE.NS"


def test_search_api_by_ticker():
    response = client.get(
        "/api/stocks/search",
        params={"query": "TCS"}
    )

    assert response.status_code == 200
    assert response.json()["results"][0]["company"] == "Tata Consultancy Services"


def test_search_api_no_results():
    response = client.get(
        "/api/stocks/search",
        params={"query": "XYZ123"}
    )

    assert response.status_code == 200
    assert response.json()["results"] == []