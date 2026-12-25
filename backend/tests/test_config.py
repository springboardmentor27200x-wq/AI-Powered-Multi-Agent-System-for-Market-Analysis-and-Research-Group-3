import pytest
from pydantic import ValidationError

from app.config import Settings

SECRET = "x" * 32


@pytest.fixture(autouse=True)
def runtime_config(monkeypatch):
    monkeypatch.delenv("PROVIDER_MODE", raising=False)


def test_production_requires_secure_cookies():
    with pytest.raises(ValidationError, match="cookie_secure"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret=SECRET,
            cookie_secure=False,
        )


def test_production_rejects_the_default_secret():
    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret="dev-secret-change-me-0123456789abcdef",
            cookie_secure=True,
        )


def test_production_accepts_hardened_settings():
    settings = Settings(
        _env_file=None,
        environment="production",
        jwt_secret=SECRET,
        cookie_secure=True,
        cors_origins="https://app.example.com, https://preview.example.com:8443",
    )
    assert settings.cookie_secure
    assert settings.cors_origin_list == [
        "https://app.example.com",
        "https://preview.example.com:8443",
    ]


@pytest.mark.parametrize(
    "origins",
    ["", "*", "https://*.example.com", "http://localhost", "https://user@host", "https://host/a"],
)
def test_production_requires_explicit_https_origins(origins):
    with pytest.raises(ValidationError, match="cors_origins"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret=SECRET,
            cookie_secure=True,
            cors_origins=origins,
        )


def test_samesite_none_requires_secure_cookies():
    with pytest.raises(ValidationError, match="cookie_samesite"):
        Settings(
            _env_file=None,
            environment="test",
            jwt_secret=SECRET,
            cookie_samesite="none",
            cookie_secure=False,
        )
