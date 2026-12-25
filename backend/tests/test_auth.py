from datetime import timedelta

import pytest

from app.security import create_access_token
from tests.conftest import register

EMAIL = "analyst@example.com"
PASSWORD = "correcthorse1"


def _login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_register_sets_cookies_and_hides_hash(client):
    email, _, body = register(client, EMAIL)
    assert body["email"] == email
    assert body["market_pref"] == "US"
    assert body["default_period"] == "2Y"
    assert "password_hash" not in body
    assert client.cookies.get("access_token")
    assert client.cookies.get("refresh_token")


def test_duplicate_email_conflicts(client):
    register(client, EMAIL)
    response = client.post(
        "/api/auth/register", json={"email": EMAIL, "password": "anotherpass1"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


def test_short_password_rejected(client):
    response = client.post("/api/auth/register", json={"email": EMAIL, "password": "short"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_wrong_password_and_unknown_email_share_message(client):
    register(client, EMAIL)
    wrong = _login(client, EMAIL, "wrongpassword1")
    unknown = _login(client, "nobody@example.com", "wrongpassword1")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "invalid_credentials"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_me_via_cookie_and_bearer(client):
    register(client, EMAIL)
    token = client.cookies.get("access_token")
    by_cookie = client.get("/api/auth/me")
    assert by_cookie.status_code == 200
    client.cookies.clear()
    by_bearer = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert by_bearer.status_code == 200
    assert by_bearer.json()["email"] == EMAIL


def test_me_requires_authentication(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_expired_access_token_rejected(client):
    _, _, user = register(client, EMAIL)
    expired = create_access_token(user["id"], ttl=-timedelta(minutes=1))
    client.cookies.clear()
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


def test_garbage_token_rejected(client):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


def test_patch_me_persists(client):
    register(client, EMAIL)
    response = client.patch(
        "/api/auth/me",
        json={"full_name": "Renamed", "market_pref": "IN", "default_period": "5Y"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Renamed"
    assert body["market_pref"] == "IN"
    assert body["default_period"] == "5Y"
    assert client.get("/api/auth/me").json()["market_pref"] == "IN"


def test_patch_me_requires_a_field(client):
    register(client, EMAIL)
    assert client.patch("/api/auth/me", json={}).status_code == 422


def test_refresh_rotates_and_revokes_replay(client):
    register(client, EMAIL)
    first_refresh = client.cookies.get("refresh_token")
    assert client.post("/api/auth/refresh").status_code == 204
    second_refresh = client.cookies.get("refresh_token")
    assert second_refresh and second_refresh != first_refresh

    # Replaying the rotated token is treated as reuse: 401 and the family dies.
    client.cookies.clear()
    replayed = client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={first_refresh}"}
    )
    assert replayed.status_code == 401
    killed = client.post(
        "/api/auth/refresh", headers={"Cookie": f"refresh_token={second_refresh}"}
    )
    assert killed.status_code == 401


def test_refresh_without_cookie_rejected(client):
    response = client.post("/api/auth/refresh")
    assert response.status_code == 401


def test_purge_expired_refresh_tokens(db_session):
    from datetime import UTC, datetime

    from app.models import RefreshToken, User
    from app.services.auth_service import purge_expired_refresh_tokens

    user = User(email="purge@example.com", password_hash="x")
    db_session.add(user)
    db_session.commit()
    now = datetime.now(UTC).replace(tzinfo=None)
    db_session.add_all(
        [
            RefreshToken(
                user_id=user.id,
                token_hash="a" * 64,
                expires_at=now - timedelta(days=30),
                revoked_at=now - timedelta(days=30),
            ),
            RefreshToken(
                user_id=user.id,
                token_hash="b" * 64,
                expires_at=now + timedelta(days=1),
            ),
        ]
    )
    db_session.commit()

    assert purge_expired_refresh_tokens(db_session, retention_days=7) == 1
    assert db_session.query(RefreshToken).count() == 1


def test_logout_revokes_refresh_token(client):
    register(client, EMAIL)
    refresh = client.cookies.get("refresh_token")
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.clear()
    response = client.post("/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh}"})
    assert response.status_code == 401


def test_password_change_requires_current_password(client):
    register(client, EMAIL)
    response = client.post(
        "/api/auth/password/change",
        json={"current_password": "nope-nope-nope", "new_password": "brandnewpass1"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_current_password"


def test_password_change_revokes_all_sessions(client):
    register(client, EMAIL)
    refresh = client.cookies.get("refresh_token")
    response = client.post(
        "/api/auth/password/change",
        json={"current_password": PASSWORD, "new_password": "brandnewpass1"},
    )
    assert response.status_code == 204
    client.cookies.clear()
    replay = client.post("/api/auth/refresh", headers={"Cookie": f"refresh_token={refresh}"})
    assert replay.status_code == 401
    assert _login(client, EMAIL, "brandnewpass1").status_code == 200


def test_login_rate_limit_locks_account(client):
    register(client, EMAIL)
    for _ in range(5):
        assert _login(client, EMAIL, "wrongpassword1").status_code == 401
    blocked = _login(client, EMAIL, PASSWORD)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_attempts"
    assert int(blocked.headers["Retry-After"]) >= 1


@pytest.mark.parametrize("bad_email", ["not-an-email", "@example.com"])
def test_invalid_email_rejected(client, bad_email):
    response = client.post(
        "/api/auth/register", json={"email": bad_email, "password": PASSWORD}
    )
    assert response.status_code == 422
