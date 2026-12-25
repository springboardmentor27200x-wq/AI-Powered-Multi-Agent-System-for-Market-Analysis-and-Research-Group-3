import pytest

from app.deps import require_owned_task_or_404
from app.errors import AppError
from app.models import Market, Period, ResearchTask, User
from app.security import hash_password
from tests.conftest import register


def _make_user(db, email: str) -> User:
    user = User(email=email, password_hash=hash_password("correcthorse1"), market_pref=Market.US)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_task(db, user: User) -> ResearchTask:
    task = ResearchTask(
        user_id=user.id,
        ticker="AAPL",
        market=Market.US,
        requested_period=Period.Y2,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def test_owner_can_load_task(db_session):
    user = _make_user(db_session, "owner@example.com")
    task = _make_task(db_session, user)
    assert require_owned_task_or_404(db_session, task.id, user).id == task.id


def test_other_users_task_is_not_found(db_session):
    owner = _make_user(db_session, "owner@example.com")
    intruder = _make_user(db_session, "intruder@example.com")
    task = _make_task(db_session, owner)
    with pytest.raises(AppError) as caught:
        require_owned_task_or_404(db_session, task.id, intruder)
    assert caught.value.status_code == 404
    assert caught.value.code == "task_not_found"


def test_missing_task_is_not_found(db_session):
    user = _make_user(db_session, "owner@example.com")
    with pytest.raises(AppError) as caught:
        require_owned_task_or_404(db_session, 999_999, user)
    assert caught.value.status_code == 404


def test_sessions_are_isolated(client):
    register(client, "first@example.com")
    assert client.get("/api/auth/me").json()["email"] == "first@example.com"
    client.post("/api/auth/logout")
    client.cookies.clear()
    register(client, "second@example.com")
    assert client.get("/api/auth/me").json()["email"] == "second@example.com"
