import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.db.database import Base, get_db
from app.security import decode_access_token


TEST_DATABASE_URL = "sqlite://"

engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


@pytest.fixture
def client():
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)


def test_signup_success(client):
    response = client.post(
        "/api/auth/signup",
        json={
            "email": "test@example.com",
            "password": "TestPassword123"
        }
    )

    assert response.status_code == 201
    assert response.json()["email"] == "test@example.com"
    assert "password" not in response.json()


def test_duplicate_signup(client):
    user = {
        "email": "test@example.com",
        "password": "TestPassword123"
    }

    client.post("/api/auth/signup", json=user)

    response = client.post(
        "/api/auth/signup",
        json=user
    )

    assert response.status_code == 409


def test_login_success(client):
    user = {
        "email": "test@example.com",
        "password": "TestPassword123"
    }

    client.post("/api/auth/signup", json=user)

    response = client.post(
        "/api/auth/login",
        json=user
    )

    assert response.status_code == 200

    data = response.json()

    assert data["token_type"] == "bearer"
    assert "access_token" in data
    assert decode_access_token(data["access_token"]) == data["user_id"]


def test_login_wrong_password(client):
    client.post(
        "/api/auth/signup",
        json={
            "email": "test@example.com",
            "password": "TestPassword123"
        }
    )

    response = client.post(
        "/api/auth/login",
        json={
            "email": "test@example.com",
            "password": "WrongPassword123"
        }
    )

    assert response.status_code == 401


def test_invalid_email(client):
    response = client.post(
        "/api/auth/signup",
        json={
            "email": "invalid-email",
            "password": "TestPassword123"
        }
    )

    assert response.status_code == 422


def test_short_password(client):
    response = client.post(
        "/api/auth/signup",
        json={
            "email": "test@example.com",
            "password": "123"
        }
    )

    assert response.status_code == 422