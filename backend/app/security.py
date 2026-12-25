import base64
import hashlib
import hmac
import json
import secrets
import time


ITERATIONS = 310_000


def create_session_token(user_id: int, expires_at: int, secret_key: bytes) -> str:
    header = _encode_segment({"alg": "HS256", "typ": "JWT"})
    payload = _encode_segment(
        {
            "sub": str(user_id),
            "exp": expires_at,
            "iat": int(time.time()),
            "jti": secrets.token_urlsafe(16),
        }
    )
    signing_input = f"{header}.{payload}"
    signature = hmac.new(
        secret_key, signing_input.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{signing_input}.{_encode_bytes(signature)}"


def verify_session_token(token: str, secret_key: bytes) -> dict | None:
    try:
        header_segment, payload_segment, signature_segment = token.split(".")
        signing_input = f"{header_segment}.{payload_segment}"
        expected_signature = hmac.new(
            secret_key, signing_input.encode("ascii"), hashlib.sha256
        ).digest()
        actual_signature = _decode_bytes(signature_segment)
        if not hmac.compare_digest(actual_signature, expected_signature):
            return None

        header = json.loads(_decode_bytes(header_segment))
        payload = json.loads(_decode_bytes(payload_segment))
        if header != {"alg": "HS256", "typ": "JWT"} or not isinstance(payload, dict):
            return None
        subject = payload.get("sub")
        expiration = payload.get("exp")
        token_id = payload.get("jti")
        if (
            not isinstance(subject, str)
            or not subject.isdigit()
            or not isinstance(expiration, int)
            or isinstance(expiration, bool)
            or expiration <= int(time.time())
            or not isinstance(token_id, str)
            or not token_id
        ):
            return None
        return payload
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _encode_segment(value: dict) -> str:
    return _encode_bytes(json.dumps(value, separators=(",", ":")).encode("utf-8"))


def _encode_bytes(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _decode_bytes(value: str) -> bytes:
    if not value or any(
        character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        for character in value
    ):
        raise ValueError("Invalid base64url segment")
    padded_value = value + "=" * (-len(value) % 4)
    decoded = base64.b64decode(padded_value, altchars=b"-_", validate=True)
    if _encode_bytes(decoded) != value:
        raise ValueError("Non-canonical base64url segment")
    return decoded


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, ITERATIONS
    )
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = encoded_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
