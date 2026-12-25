import pytest


def test_health_endpoint(anon_client):
    response = anon_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "database" in data
    assert data["database"]["connected"] is True


def test_root_endpoint(anon_client):
    response = anon_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "docs_url" in data


def test_stock_search_api_requires_auth_and_works_authenticated(anon_client, auth_client):
    unauth = anon_client.get("/api/v1/stocks/search?q=TCS")
    assert unauth.status_code == 401

    response = auth_client.get("/api/v1/stocks/search?q=TCS")
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "TCS"
    assert len(data["results"]) > 0
    assert data["results"][0]["ticker"] == "TCS"


def test_stock_not_found(auth_client):
    response = auth_client.get("/api/v1/stocks/999999")
    assert response.status_code == 404


def test_data_sources_endpoint_admin_only(auth_client, admin_client):
    user_res = auth_client.get("/api/v1/sources")
    assert user_res.status_code == 403

    response = admin_client.get("/api/v1/sources")
    assert response.status_code == 200
    data = response.json()
    assert "sources" in data
    assert data["total_sources"] >= 3
