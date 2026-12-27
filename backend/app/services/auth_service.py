from collections import OrderedDict, deque
import datetime
import hashlib
import hmac
import secrets
import time
from threading import Lock
from typing import Optional, Tuple
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db import models

_REGISTRATION_ADVISORY_LOCK_KEY = 72000010

# Weak common passwords blocked at registration, reset, and change-password
_COMMON_WEAK_PASSWORDS = {
    "password", "password123", "12345678", "123456789", "1234567890",
    "qwerty123", "admin123", "letmein123", "welcome123", "iloveyou",
    "changeme", "trustno1", "monkey123", "dragon123", "test1234",
    "equitylens", "stockanalyst"
}


class SlidingWindowRateLimiter:
    """Thread-safe bounded-memory in-memory sliding-window rate limiter keyed by account and client IP."""

    def __init__(self, max_keys: int = 10000):
        self._lock = Lock()
        self._max_keys = max(100, int(max_keys))
        self._attempts: OrderedDict[str, deque[float]] = OrderedDict()

    def _prune_key(self, key: str, cutoff: float) -> Optional[deque[float]]:
        q = self._attempts.get(key)
        if q is None:
            return None
        while q and q[0] < cutoff:
            q.popleft()
        if not q:
            self._attempts.pop(key, None)
            return None
        self._attempts.move_to_end(key)
        return q

    def is_limited(self, key: str, max_attempts: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._prune_key(key, cutoff)
            return bool(q and len(q) >= max_attempts)

    def record_attempt(self, key: str, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._attempts.get(key)
            if q is None:
                while len(self._attempts) >= self._max_keys:
                    self._attempts.popitem(last=False)
                q = deque()
                self._attempts[key] = q
            else:
                while q and q[0] < cutoff:
                    q.popleft()
                self._attempts.move_to_end(key)
            q.append(now)

    def clear_key(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def reset_all(self) -> None:
        with self._lock:
            self._attempts.clear()


rate_limiter = SlidingWindowRateLimiter()


class AuthService:
    """Handles password hashing (Argon2id), session tokens, CSRF verification, and login auditing."""

    def __init__(self):
        self._ph = PasswordHasher()

    def hash_password(self, plain_password: str) -> str:
        return self._ph.hash(plain_password)

    def verify_password(self, password_hash: str, plain_password: str) -> bool:
        try:
            return self._ph.verify(password_hash, plain_password)
        except (VerifyMismatchError, InvalidHashError, Exception):
            return False

    def validate_password_strength(self, password: str, email: str = "", full_name: str = "") -> Optional[str]:
        """Validates passphrase length and blocks trivial weak passwords without arbitrary symbol rules."""
        if not password or len(password.strip()) == 0:
            return "Password cannot be blank."
        if len(password) < 8:
            return "Password must be at least 8 characters long."
        if len(password) > 128:
            return "Password must not exceed 128 characters."
        lowered = password.strip().lower()
        if lowered in _COMMON_WEAK_PASSWORDS:
            return "This password is too common. Please choose a stronger passphrase."
        if email and lowered == email.strip().lower():
            return "Password cannot be identical to your email address."
        if full_name and len(full_name.strip()) >= 4 and lowered == full_name.strip().lower():
            return "Password cannot be identical to your name."
        return None

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @staticmethod
    def generate_opaque_token() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def verify_csrf(session_csrf: str, header_csrf: Optional[str]) -> bool:
        if not session_csrf or not header_csrf:
            return False
        return hmac.compare_digest(session_csrf, header_csrf.strip())

    def record_login_attempt(
        self,
        db: Session,
        user_id: Optional[int],
        attempted_email: Optional[str],
        status: str,
        failure_category: Optional[str] = None
    ) -> None:
        try:
            entry = models.LoginHistory(
                user_id=user_id,
                attempted_email=(attempted_email or "")[:256].lower() or None,
                login_status=status,
                failure_category=failure_category,
                attempted_at=datetime.datetime.now(datetime.timezone.utc)
            )
            db.add(entry)
            db.commit()
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to record login history: {type(e).__name__}")

    def get_standard_user_count(self, db: Session) -> int:
        """Returns total standard USER accounts (excluding ADMIN accounts)."""
        return int(
            db.query(func.count(models.User.id))
            .filter(func.upper(models.User.role) == "USER")
            .scalar()
            or 0
        )

    def is_registration_capacity_reached(self, db: Session) -> bool:
        """Returns True once standard USER accounts reach settings.MAX_REGISTERED_USERS."""
        max_users = max(0, int(getattr(settings, "MAX_REGISTERED_USERS", 10)))
        return self.get_standard_user_count(db) >= max_users

    def register_user(
        self,
        db: Session,
        full_name: str,
        email: str,
        password: str,
        organization: Optional[str] = None,
        professional_role: Optional[str] = None
    ) -> models.User:
        normalized_email = email.strip().lower()
        pw_err = self.validate_password_strength(password, email=normalized_email, full_name=full_name)
        if pw_err:
            raise ValueError(f"PASSWORD_WEAK:{pw_err}")

        # Serialize concurrent registrations across transactions in PostgreSQL (no table-owner lock needed)
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _REGISTRATION_ADVISORY_LOCK_KEY})

        existing = (
            db.query(models.User)
            .filter(func.lower(models.User.email) == normalized_email)
            .first()
        )
        if existing:
            db.rollback()
            raise ValueError("EMAIL_EXISTS")

        if self.is_registration_capacity_reached(db):
            db.rollback()
            raise ValueError("REGISTRATION_CAPACITY_REACHED")

        now = datetime.datetime.now(datetime.timezone.utc)
        user = models.User(
            full_name=full_name.strip(),
            email=normalized_email,
            password_hash=self.hash_password(password),
            organization=organization.strip() if organization and organization.strip() else None,
            professional_role=professional_role.strip() if professional_role and professional_role.strip() else None,
            role="USER",  # Public registration always receives normal USER role
            is_active=True,
            created_at=now,
            updated_at=now
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise ValueError("EMAIL_EXISTS")
        db.refresh(user)
        logger.info(f"Registered new user ID={user.id} role={user.role}")
        return user

    def authenticate_and_create_session(
        self,
        db: Session,
        email: str,
        password: str,
        client_host: str
    ) -> Tuple[Optional[models.User], Optional[str], Optional[str], Optional[str]]:
        """
        Verifies credentials with per-account and per-client rate limiting.
        Returns (user, raw_session_token, csrf_token, error_code).
        error_code is one of: None, 'RATE_LIMITED', 'INVALID_CREDENTIALS', 'ACCOUNT_DISABLED'.
        """
        normalized_email = email.strip().lower()
        window = settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
        max_acct = settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS
        max_ip = max_acct * 3

        ip_key = f"login_ip:{client_host}"
        acct_key = f"login_acct:{normalized_email}"

        if rate_limiter.is_limited(ip_key, max_ip, window) or rate_limiter.is_limited(acct_key, max_acct, window):
            candidate = db.query(models.User).filter(models.User.email == normalized_email).first()
            self.record_login_attempt(
                db,
                user_id=candidate.id if candidate else None,
                attempted_email=normalized_email,
                status="RATE_LIMITED",
                failure_category="RATE_LIMIT_EXCEEDED"
            )
            return None, None, None, "RATE_LIMITED"

        # Serialize with concurrent password reset/change on the same User row
        user = (
            db.query(models.User)
            .filter(models.User.email == normalized_email)
            .with_for_update()
            .first()
        )

        if not user or not self.verify_password(user.password_hash, password):
            db.rollback()
            rate_limiter.record_attempt(ip_key, window)
            rate_limiter.record_attempt(acct_key, window)
            self.record_login_attempt(
                db,
                user_id=user.id if user else None,
                attempted_email=normalized_email,
                status="FAILED",
                failure_category="INVALID_CREDENTIALS"
            )
            return None, None, None, "INVALID_CREDENTIALS"

        if not user.is_active:
            db.rollback()
            self.record_login_attempt(
                db,
                user_id=user.id,
                attempted_email=normalized_email,
                status="INACTIVE",
                failure_category="ACCOUNT_DISABLED"
            )
            return None, None, None, "ACCOUNT_DISABLED"

        # Successful login: clear account failed limiter and create session
        rate_limiter.clear_key(acct_key)

        now = datetime.datetime.now(datetime.timezone.utc)
        expires_at = now + datetime.timedelta(hours=settings.SESSION_EXPIRE_HOURS)
        raw_token = self.generate_opaque_token()
        csrf_token = self.generate_opaque_token()

        session_row = models.UserSession(
            user_id=user.id,
            token_hash=self.hash_token(raw_token),
            csrf_token=csrf_token,
            created_at=now,
            expires_at=expires_at,
            revoked_at=None
        )
        user.last_login_at = now

        db.add(session_row)
        db.commit()
        db.refresh(user)

        self.record_login_attempt(
            db,
            user_id=user.id,
            attempted_email=normalized_email,
            status="SUCCESS",
            failure_category=None
        )
        logger.info(f"User ID={user.id} authenticated successfully.")
        return user, raw_token, csrf_token, None

    def get_session_by_raw_token(
        self,
        db: Session,
        raw_token: str
    ) -> Optional[Tuple[models.User, models.UserSession]]:
        if not raw_token:
            return None
        token_hash = self.hash_token(raw_token)
        now = datetime.datetime.now(datetime.timezone.utc)

        row = (
            db.query(models.UserSession, models.User)
            .join(models.User, models.UserSession.user_id == models.User.id)
            .filter(
                models.UserSession.token_hash == token_hash,
                models.UserSession.revoked_at.is_(None),
                models.UserSession.expires_at > now
            )
            .first()
        )
        if not row:
            return None
        session_obj, user_obj = row
        if not user_obj.is_active:
            return None
        return user_obj, session_obj

    def revoke_session_by_raw_token(self, db: Session, raw_token: str) -> bool:
        if not raw_token:
            return False
        token_hash = self.hash_token(raw_token)
        session_obj = (
            db.query(models.UserSession)
            .filter(
                models.UserSession.token_hash == token_hash,
                models.UserSession.revoked_at.is_(None)
            )
            .first()
        )
        if not session_obj:
            return False
        session_obj.revoked_at = datetime.datetime.now(datetime.timezone.utc)
        db.commit()
        return True

    def revoke_all_user_sessions(
        self,
        db: Session,
        user_id: int,
        now: Optional[datetime.datetime] = None,
    ) -> int:
        ts = now or datetime.datetime.now(datetime.timezone.utc)
        updated = (
            db.query(models.UserSession)
            .filter(
                models.UserSession.user_id == user_id,
                models.UserSession.revoked_at.is_(None),
            )
            .update({models.UserSession.revoked_at: ts}, synchronize_session=False)
        )
        return int(updated or 0)

    def revoke_outstanding_reset_tokens(
        self,
        db: Session,
        user_id: int,
        now: Optional[datetime.datetime] = None,
        exclude_token_id: Optional[int] = None,
    ) -> int:
        ts = now or datetime.datetime.now(datetime.timezone.utc)
        query = db.query(models.PasswordResetToken).filter(
            models.PasswordResetToken.user_id == user_id,
            models.PasswordResetToken.used_at.is_(None),
            models.PasswordResetToken.revoked_at.is_(None),
        )
        if exclude_token_id is not None:
            query = query.filter(models.PasswordResetToken.id != exclude_token_id)
        updated = query.update({models.PasswordResetToken.revoked_at: ts}, synchronize_session=False)
        return int(updated or 0)

    def cleanup_expired_reset_tokens(self, db: Session, retention_hours: int = 24) -> int:
        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=max(1, int(retention_hours)))
        deleted = (
            db.query(models.PasswordResetToken)
            .filter(
                (models.PasswordResetToken.expires_at < cutoff)
                | (
                    models.PasswordResetToken.used_at.isnot(None)
                    & (models.PasswordResetToken.used_at < cutoff)
                )
                | (
                    models.PasswordResetToken.revoked_at.isnot(None)
                    & (models.PasswordResetToken.revoked_at < cutoff)
                )
            )
            .delete(synchronize_session=False)
        )
        return int(deleted or 0)

    def issue_password_reset_token(
        self,
        db: Session,
        email: str,
    ) -> Optional[Tuple[int, str, str, str, int]]:
        """
        Issues a single-use SHA-256 hashed password reset token using canonical User-first lock ordering.
        Commits and releases row locks before returning so external SMTP delivery never holds DB locks open.
        Returns (user_id, email, full_name, raw_token, token_id) or None if account missing/inactive.
        """
        normalized_email = (email or "").strip().lower()
        user = (
            db.query(models.User)
            .filter(models.User.email == normalized_email)
            .with_for_update()
            .first()
        )
        if not user or not user.is_active:
            db.rollback()
            return None

        now = datetime.datetime.now(datetime.timezone.utc)
        self.revoke_outstanding_reset_tokens(db, user.id, now=now)
        self.cleanup_expired_reset_tokens(db)

        raw_token = self.generate_opaque_token()
        token_hash = self.hash_token(raw_token)
        expires_at = now + datetime.timedelta(minutes=int(settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES))

        row = models.PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            created_at=now,
            expires_at=expires_at,
            used_at=None,
            revoked_at=None,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        logger.info(f"Issued password reset token ID={row.id} for user ID={user.id}")
        return user.id, user.email, user.full_name, raw_token, row.id

    def revoke_reset_token_by_id(self, db: Session, token_id: int) -> bool:
        """Marks an undelivered reset token revoked in its own short transaction."""
        now = datetime.datetime.now(datetime.timezone.utc)
        updated = (
            db.query(models.PasswordResetToken)
            .filter(
                models.PasswordResetToken.id == token_id,
                models.PasswordResetToken.used_at.is_(None),
                models.PasswordResetToken.revoked_at.is_(None),
            )
            .update({models.PasswordResetToken.revoked_at: now}, synchronize_session=False)
        )
        db.commit()
        return bool(updated)

    @staticmethod
    def _ensure_aware_utc(dt: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
        if dt is None:
            return None
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=datetime.timezone.utc)

    def reset_password_with_token(
        self,
        db: Session,
        raw_token: str,
        new_password: str,
        confirm_password: str,
    ) -> models.User:
        """
        Atomically consumes a valid single-use reset token using canonical User -> PasswordResetToken lock order,
        updates Argon2id password hash, revokes all active sessions, and clears failed login lockouts.
        """
        if new_password != confirm_password:
            raise ValueError("PASSWORD_MISMATCH")

        cleaned_token = (raw_token or "").strip()
        if not cleaned_token:
            raise ValueError("INVALID_OR_EXPIRED_TOKEN")

        token_hash = self.hash_token(cleaned_token)
        lookup = (
            db.query(models.PasswordResetToken.id, models.PasswordResetToken.user_id)
            .filter(models.PasswordResetToken.token_hash == token_hash)
            .first()
        )
        if not lookup:
            raise ValueError("INVALID_OR_EXPIRED_TOKEN")

        token_id, user_id = lookup

        # Canonical lock order: User row FIRST, then PasswordResetToken row
        user = (
            db.query(models.User)
            .filter(models.User.id == user_id)
            .with_for_update()
            .first()
        )
        token_row = (
            db.query(models.PasswordResetToken)
            .filter(models.PasswordResetToken.id == token_id)
            .with_for_update()
            .first()
        )

        now = datetime.datetime.now(datetime.timezone.utc)
        expires_at = self._ensure_aware_utc(token_row.expires_at if token_row else None)
        if (
            not user
            or not user.is_active
            or not token_row
            or token_row.used_at is not None
            or token_row.revoked_at is not None
            or expires_at is None
            or expires_at <= now
        ):
            db.rollback()
            raise ValueError("INVALID_OR_EXPIRED_TOKEN")

        pw_err = self.validate_password_strength(new_password, email=user.email, full_name=user.full_name)
        if pw_err:
            db.rollback()
            raise ValueError(f"PASSWORD_WEAK:{pw_err}")

        if self.verify_password(user.password_hash, new_password):
            db.rollback()
            raise ValueError("PASSWORD_REUSE")

        user.password_hash = self.hash_password(new_password)
        user.updated_at = now
        token_row.used_at = now
        self.revoke_outstanding_reset_tokens(db, user.id, now=now, exclude_token_id=token_row.id)
        self.revoke_all_user_sessions(db, user.id, now=now)

        audit_entry = models.LoginHistory(
            user_id=user.id,
            attempted_email=user.email,
            login_status="PASSWORD_RESET",
            failure_category=None,
            attempted_at=now,
        )
        db.add(audit_entry)
        db.commit()
        db.refresh(user)

        rate_limiter.clear_key(f"login_acct:{user.email}")
        rate_limiter.clear_key(f"chg_pwd_user:{user.id}")
        logger.info(f"Password reset completed for user ID={user.id}; active sessions revoked.")
        return user

    def change_authenticated_password(
        self,
        db: Session,
        user_id: int,
        current_password: str,
        new_password: str,
        confirm_password: str,
    ) -> models.User:
        """
        Verifies current password under canonical User row lock with failed-attempt throttling,
        updates password hash, and revokes all active sessions and outstanding reset tokens.
        """
        chg_key = f"chg_pwd_user:{user_id}"
        window = settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
        max_attempts = settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS

        if rate_limiter.is_limited(chg_key, max_attempts=max_attempts, window_seconds=window):
            raise ValueError("RATE_LIMITED")

        if new_password != confirm_password:
            raise ValueError("PASSWORD_MISMATCH")

        user = (
            db.query(models.User)
            .filter(models.User.id == user_id)
            .with_for_update()
            .first()
        )
        if not user or not user.is_active:
            db.rollback()
            raise ValueError("ACCOUNT_INVALID")

        if not self.verify_password(user.password_hash, current_password):
            db.rollback()
            rate_limiter.record_attempt(chg_key, window)
            raise ValueError("INVALID_CURRENT_PASSWORD")

        pw_err = self.validate_password_strength(new_password, email=user.email, full_name=user.full_name)
        if pw_err:
            db.rollback()
            raise ValueError(f"PASSWORD_WEAK:{pw_err}")

        if self.verify_password(user.password_hash, new_password):
            db.rollback()
            raise ValueError("PASSWORD_REUSE")

        now = datetime.datetime.now(datetime.timezone.utc)
        user.password_hash = self.hash_password(new_password)
        user.updated_at = now
        self.revoke_outstanding_reset_tokens(db, user.id, now=now)
        self.revoke_all_user_sessions(db, user.id, now=now)

        audit_entry = models.LoginHistory(
            user_id=user.id,
            attempted_email=user.email,
            login_status="PASSWORD_CHANGED",
            failure_category=None,
            attempted_at=now,
        )
        db.add(audit_entry)
        db.commit()
        db.refresh(user)

        rate_limiter.clear_key(chg_key)
        rate_limiter.clear_key(f"login_acct:{user.email}")
        logger.info(f"Authenticated password change completed for user ID={user.id}; active sessions revoked.")
        return user


auth_service = AuthService()
