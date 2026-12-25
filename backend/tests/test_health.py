from pydantic import SecretStr


def test_health_under_api_prefix(client, app_settings, monkeypatch):
    monkeypatch.setattr(app_settings, "gemini_api_key", None)
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["provider_mode"] == "recorded"
    assert body["version"] == "0.1.0"
    assert body["report_ai_configured"] is False


def test_health_reports_ai_configured_when_key_set(client, app_settings, monkeypatch):
    monkeypatch.setattr(app_settings, "gemini_api_key", SecretStr("test-gemini-key"))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["report_ai_configured"] is True
    assert client.get("/health").json()["report_ai_configured"] is True


def test_health_at_root(client):
    assert client.get("/health").json()["status"] == "ok"


def test_openapi_docs_available(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_unknown_route_uses_error_envelope(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"]
