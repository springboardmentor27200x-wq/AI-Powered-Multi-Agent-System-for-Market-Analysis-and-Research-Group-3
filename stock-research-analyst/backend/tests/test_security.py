import time

import jwt
import pytest

from app.security import create_access_token, decode_token, hash_password, verify_password

KW = dict(secret="unit-test-secret-that-is-long-enough-32b", algorithm="HS256")


def test_hash_is_salted_and_verifies():
    h1, h2 = hash_password("hunter2hunter2"), hash_password("hunter2hunter2")
    assert h1 != h2 and h1.startswith("scrypt$")
    assert verify_password("hunter2hunter2", h1)
    assert not verify_password("wrong-password", h1)


@pytest.mark.parametrize("stored", ["", "plaintext", "scrypt$1$2", "bcrypt$a$b$c$d$e", "scrypt$x$y$z$!!$!!"])
def test_verify_rejects_malformed_hashes(stored):
    assert verify_password("anything", stored) is False


def test_token_roundtrip():
    t = create_access_token("abc123", "a@b.co", minutes=5, **KW)
    p = decode_token(t, **KW)
    assert p["sub"] == "abc123" and p["email"] == "a@b.co"


def test_expired_token_rejected():
    t = create_access_token("abc123", "a@b.co", minutes=-1, **KW)
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(t, **KW)


def test_wrong_secret_and_none_algorithm_rejected():
    t = create_access_token("abc123", "a@b.co", minutes=5, **KW)
    with pytest.raises(jwt.PyJWTError):
        decode_token(t, secret="another-secret-that-is-also-32-bytes!!", algorithm="HS256")
    forged = jwt.encode({"sub": "abc123", "exp": int(time.time()) + 60}, key=None, algorithm="none")
    with pytest.raises(jwt.PyJWTError):
        decode_token(forged, **KW)
