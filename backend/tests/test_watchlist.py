from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_sessionmaker
from app.models import SavedStock, User
from tests.conftest import instrument_id, register


def test_watchlist_requires_authentication(client, seeded):
    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    assert client.get("/api/watchlist").status_code == 401
    assert client.post("/api/watchlist", json={"instrument_id": iid}).status_code == 401
    assert client.delete(f"/api/watchlist/{iid}").status_code == 401


def test_watchlist_crud_ordering_and_idempotency(auth_client, seeded):
    aapl_id = instrument_id(seeded, "AAPL", "NASDAQ")
    tcs_id = instrument_id(seeded, "TCS", "NSE")

    empty = auth_client.get("/api/watchlist")
    assert empty.status_code == 200
    assert empty.json() == {"items": []}

    created_first = auth_client.post("/api/watchlist", json={"instrument_id": aapl_id})
    assert created_first.status_code == 201
    first_body = created_first.json()
    assert first_body["instrument"]["id"] == aapl_id
    assert first_body["instrument"]["symbol"] == "AAPL"
    assert first_body["instrument"]["sector"] == "Information Technology"
    assert first_body["created_at"]

    duplicate = auth_client.post("/api/watchlist", json={"instrument_id": aapl_id})
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == first_body["id"]

    created_second = auth_client.post("/api/watchlist", json={"instrument_id": tcs_id})
    assert created_second.status_code == 201
    second_body = created_second.json()

    listing = auth_client.get("/api/watchlist")
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert [item["instrument"]["symbol"] for item in items] == ["TCS", "AAPL"]
    assert [item["id"] for item in items] == [second_body["id"], first_body["id"]]

    deleted = auth_client.delete(f"/api/watchlist/{aapl_id}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    after_delete = auth_client.get("/api/watchlist").json()["items"]
    assert [item["instrument"]["symbol"] for item in after_delete] == ["TCS"]

    missing_delete = auth_client.delete(f"/api/watchlist/{aapl_id}")
    assert missing_delete.status_code == 404
    assert missing_delete.json()["error"]["code"] == "watchlist_item_not_found"


def test_watchlist_validation_and_missing_instrument(auth_client, seeded):
    missing = auth_client.post("/api/watchlist", json={"instrument_id": 999999})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "instrument_not_found"

    invalid = auth_client.post("/api/watchlist", json={"instrument_id": 0})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"


def test_watchlist_cross_user_isolation(client, seeded):
    aapl_id = instrument_id(seeded, "AAPL", "NASDAQ")
    register(client, email="alice@example.com")
    assert client.post("/api/watchlist", json={"instrument_id": aapl_id}).status_code == 201

    register(client, email="bob@example.com")
    assert client.get("/api/watchlist").json() == {"items": []}

    other_delete = client.delete(f"/api/watchlist/{aapl_id}")
    assert other_delete.status_code == 404
    assert other_delete.json()["error"]["code"] == "watchlist_item_not_found"

    bob_create = client.post("/api/watchlist", json={"instrument_id": aapl_id})
    assert bob_create.status_code == 201

    client.post("/api/auth/login", json={"email": "alice@example.com", "password": "correcthorse1"})
    alice_items = client.get("/api/watchlist").json()["items"]
    assert len(alice_items) == 1
    assert alice_items[0]["instrument"]["id"] == aapl_id


def test_watchlist_concurrent_duplicate_insert_returns_200(auth_client, seeded, monkeypatch):
    aapl_id = instrument_id(seeded, "AAPL", "NASDAQ")
    user = seeded.scalar(select(User))
    assert user is not None

    original_commit = Session.commit
    state = {"triggered": False}

    def commit_with_race(self: Session) -> None:
        if not state["triggered"] and any(isinstance(obj, SavedStock) for obj in self.new):
            state["triggered"] = True
            with get_sessionmaker()() as concurrent_db:
                concurrent_db.add(SavedStock(user_id=user.id, instrument_id=aapl_id))
                concurrent_db.commit()
            raise IntegrityError("INSERT", {}, Exception("UNIQUE constraint failed"))
        original_commit(self)

    monkeypatch.setattr(Session, "commit", commit_with_race)

    response = auth_client.post("/api/watchlist", json={"instrument_id": aapl_id})
    assert response.status_code == 200
    assert response.json()["instrument"]["id"] == aapl_id
    assert len(auth_client.get("/api/watchlist").json()["items"]) == 1
