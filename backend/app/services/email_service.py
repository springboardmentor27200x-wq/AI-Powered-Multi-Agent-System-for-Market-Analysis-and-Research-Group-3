"""Provider-independent transactional email service with SMTP TLS, Mailpit dev, and test adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
from html import escape
import queue
import smtplib
import ssl
from threading import Condition, Event, Lock, Thread
import time
from typing import Any, Dict, List, Optional, Tuple

from backend.app.core.config import settings, validate_frontend_base_url
from backend.app.core.logging import logger
from backend.app.db.session import SessionLocal


@dataclass
class EmailDispatchResult:
    sent: bool
    mode: str
    error_code: Optional[str] = None


class BaseEmailAdapter(ABC):
    """Provider-independent email adapter contract (supports SMTP and future HTTPS port-443 relays)."""

    mode_name: str = "base"

    @abstractmethod
    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
        from_address: str,
        from_name: str,
    ) -> EmailDispatchResult:
        raise NotImplementedError


class DisabledEmailAdapter(BaseEmailAdapter):
    mode_name = "disabled"

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
        from_address: str,
        from_name: str,
    ) -> EmailDispatchResult:
        return EmailDispatchResult(sent=False, mode=self.mode_name, error_code="EMAIL_DISABLED")


class SmtpEmailAdapter(BaseEmailAdapter):
    mode_name = "smtp"

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
        from_address: str,
        from_name: str,
    ) -> EmailDispatchResult:
        host = (settings.SMTP_HOST or "").strip()
        port = int(settings.SMTP_PORT)
        if not host or not from_address:
            return EmailDispatchResult(sent=False, mode=self.mode_name, error_code="SMTP_MISCONFIGURED")

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = formataddr((from_name or "EquityLens Security", from_address))
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        timeout = int(settings.SMTP_TIMEOUT_SECONDS)
        username = (settings.SMTP_USERNAME or "").strip()
        password = settings.SMTP_PASSWORD or ""

        try:
            if settings.SMTP_USE_SSL:
                ssl_ctx = ssl.create_default_context()
                with smtplib.SMTP_SSL(host, port, timeout=timeout, context=ssl_ctx) as client:
                    if username and password:
                        client.login(username, password)
                    client.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=timeout) as client:
                    client.ehlo()
                    if settings.SMTP_USE_TLS:
                        ssl_ctx = ssl.create_default_context()
                        client.starttls(context=ssl_ctx)
                        client.ehlo()
                    if username and password:
                        client.login(username, password)
                    client.send_message(msg)
            return EmailDispatchResult(sent=True, mode=self.mode_name)
        except (smtplib.SMTPException, OSError, TimeoutError, ssl.SSLError) as exc:
            logger.warning(f"Outbound SMTP delivery failed ({type(exc).__name__}).")
            return EmailDispatchResult(sent=False, mode=self.mode_name, error_code=type(exc).__name__)


class InMemoryTestEmailAdapter(BaseEmailAdapter):
    """Thread-safe loopback memory capture adapter strictly for unit/integration test mode."""

    mode_name = "test"

    def __init__(self):
        self._lock = Lock()
        self._outbox: List[Dict[str, str]] = []

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
        from_address: str,
        from_name: str,
    ) -> EmailDispatchResult:
        with self._lock:
            self._outbox.append(
                {
                    "to_email": to_email,
                    "subject": subject,
                    "text_body": text_body,
                    "html_body": html_body,
                    "from_address": from_address,
                    "from_name": from_name,
                }
            )
        return EmailDispatchResult(sent=True, mode=self.mode_name)

    def get_messages(self) -> List[Dict[str, str]]:
        with self._lock:
            return list(self._outbox)

    def clear(self) -> None:
        with self._lock:
            self._outbox.clear()


test_email_outbox = InMemoryTestEmailAdapter()


class EmailService:
    """High-level security email dispatcher independent of HTTP request Host headers."""

    def get_mode(self) -> str:
        return (settings.EMAIL_DELIVERY_MODE or "disabled").strip().lower()

    def is_operational(self) -> bool:
        mode = self.get_mode()
        if mode == "disabled":
            return False
        try:
            validate_frontend_base_url(settings.FRONTEND_BASE_URL)
        except ValueError:
            return False
        if mode == "smtp":
            return bool((settings.SMTP_HOST or "").strip() and (settings.EMAIL_FROM_ADDRESS or "").strip())
        if mode == "test":
            return True
        return False

    def _resolve_adapter(self) -> BaseEmailAdapter:
        mode = self.get_mode()
        if mode == "smtp":
            return SmtpEmailAdapter()
        if mode == "test":
            return test_email_outbox
        return DisabledEmailAdapter()

    @staticmethod
    def build_password_reset_url(raw_token: str) -> str:
        base_url = validate_frontend_base_url(settings.FRONTEND_BASE_URL)
        return f"{base_url}/reset-password#token={raw_token}"

    def send_password_reset_email(
        self,
        *,
        to_email: str,
        recipient_name: str,
        raw_token: str,
        expires_minutes: int,
    ) -> EmailDispatchResult:
        reset_url = self.build_password_reset_url(raw_token)
        safe_name = (recipient_name or "EquityLens User").strip()
        subject = f"{settings.BRAND_NAME} — Password Reset Instructions"

        text_body = (
            f"Hello {safe_name},\n\n"
            f"We received a request to reset the password for your {settings.BRAND_NAME} account.\n\n"
            f"Open this link within {expires_minutes} minutes to choose a new password:\n"
            f"{reset_url}\n\n"
            f"For your security, this link can only be used once and will invalidate all active sessions after completion.\n"
            f"If you did not request a password reset, you can safely ignore this message.\n\n"
            f"— {settings.BRAND_NAME} Security"
        )

        esc_name = escape(safe_name)
        esc_brand = escape(settings.BRAND_NAME)
        esc_url = escape(reset_url, quote=True)
        html_body = (
            f"<html><body style='font-family:Segoe UI,Arial,sans-serif;color:#182B42;line-height:1.6;'>"
            f"<div style='max-width:560px;margin:20px auto;padding:24px;border:1px solid #DCE2E9;border-radius:6px;'>"
            f"<h2 style='margin-top:0;color:#172B45;font-size:18px;'>{esc_brand} Password Reset</h2>"
            f"<p>Hello {esc_name},</p>"
            f"<p>We received a request to reset the password for your {esc_brand} account. "
            f"This single-use link expires in <strong>{int(expires_minutes)} minutes</strong>.</p>"
            f"<p style='margin:22px 0;'>"
            f"<a href='{esc_url}' style='background:#285B9E;color:#FFFFFF;padding:10px 18px;text-decoration:none;border-radius:4px;font-weight:600;display:inline-block;'>Reset Password</a>"
            f"</p>"
            f"<p style='font-size:12px;color:#64748B;'>If you did not request this reset, no action is needed and your current password remains unchanged.</p>"
            f"</div></body></html>"
        )

        adapter = self._resolve_adapter()
        return adapter.send(
            to_email=to_email,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            from_address=(settings.EMAIL_FROM_ADDRESS or "noreply@equitylens.local").strip(),
            from_name=(settings.EMAIL_FROM_NAME or "EquityLens Security").strip(),
        )


email_service = EmailService()


@dataclass(frozen=True)
class RecoveryDispatchJob:
    """Ephemeral queue payload storing ONLY target email & sequence (never plaintext tokens or DB sessions)."""

    seq: int
    email: str
    enqueued_mono: float


class PasswordRecoveryDispatcher:
    """
    Bounded in-process asynchronous dispatcher for password recovery token issuance and email delivery (W1-SEC-01).
    Decouples account lookup, DB locking, and synchronous SMTP latency from the public HTTP /forgot-password response.
    """

    def __init__(self):
        self._state_lock = Lock()
        self._idle_cond = Condition(self._state_lock)
        self._queue: Optional[queue.Queue] = None
        self._workers: List[Thread] = []
        self._running: bool = False
        self._stop_event = Event()
        self._seq_counter: int = 0
        self._latest_seq_by_email: Dict[str, int] = {}
        self._pending_jobs: int = 0
        self._maxsize_override: Optional[int] = None
        self._workers_override: Optional[int] = None
        self._max_age_override: Optional[float] = None
        self._test_worker_delay_seconds: float = 0.0

    def _effective_maxsize(self) -> int:
        if self._maxsize_override is not None:
            return max(1, int(self._maxsize_override))
        return max(1, int(getattr(settings, "PASSWORD_RESET_QUEUE_MAXSIZE", 64) or 64))

    def _effective_workers(self) -> int:
        if self._workers_override is not None:
            return max(1, int(self._workers_override))
        return max(1, int(getattr(settings, "PASSWORD_RESET_WORKER_CONCURRENCY", 2) or 2))

    def _effective_max_age(self) -> float:
        if self._max_age_override is not None:
            return max(0.01, float(self._max_age_override))
        return max(1.0, float(getattr(settings, "PASSWORD_RESET_JOB_MAX_AGE_SECONDS", 120) or 120))

    def start(self) -> None:
        with self._state_lock:
            if self._running:
                return
            self._stop_event.clear()
            self._queue = queue.Queue(maxsize=self._effective_maxsize())
            worker_cnt = self._effective_workers()
            self._workers = []
            for idx in range(worker_cnt):
                t = Thread(
                    target=self._worker_loop,
                    args=(self._queue, self._stop_event),
                    name=f"pwd-recovery-{idx + 1}",
                    daemon=True,
                )
                t.start()
                self._workers.append(t)
            self._running = True

    def stop(self, wait: bool = True, timeout: float = 3.0) -> None:
        with self._state_lock:
            if not self._running and not self._workers:
                return
            self._stop_event.set()
            workers_to_join = list(self._workers)
            self._workers = []
            self._running = False
            self._idle_cond.notify_all()
        if wait:
            deadline = time.monotonic() + max(0.1, float(timeout))
            for t in workers_to_join:
                rem = max(0.05, deadline - time.monotonic())
                t.join(timeout=rem)

    def reconfigure(
        self,
        *,
        maxsize: Optional[int] = None,
        workers: Optional[int] = None,
        max_age_seconds: Optional[float] = None,
        start_workers: bool = True,
    ) -> None:
        """Stops existing workers and resets queue capacity cleanly (strictly for deterministic testing)."""
        self.stop(wait=True, timeout=2.0)
        with self._state_lock:
            self._maxsize_override = maxsize
            self._workers_override = workers
            self._max_age_override = max_age_seconds
            self._queue = queue.Queue(maxsize=self._effective_maxsize())
            self._latest_seq_by_email.clear()
            self._pending_jobs = 0
            self._seq_counter = 0
            self._test_worker_delay_seconds = 0.0
        if start_workers:
            self.start()

    def reset_for_tests(self) -> None:
        self.reconfigure(maxsize=None, workers=None, max_age_seconds=None, start_workers=True)

    def wait_for_idle(self, timeout: float = 5.0) -> bool:
        deadline = time.monotonic() + max(0.05, float(timeout))
        with self._idle_cond:
            while self._pending_jobs > 0:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    return False
                self._idle_cond.wait(timeout=rem)
            return True

    def enqueue(self, email: str) -> Tuple[bool, Optional[int]]:
        """
        Attempts non-blocking enqueue onto the bounded recovery queue.
        Returns (accepted, seq). Guarantees identical saturation behavior regardless of account existence.
        """
        normalized = (email or "").strip().lower()
        with self._state_lock:
            if not self._running or self._queue is None:
                self._stop_event.clear()
                self._queue = queue.Queue(maxsize=self._effective_maxsize())
                self._workers = []
                for idx in range(self._effective_workers()):
                    t = Thread(
                        target=self._worker_loop,
                        args=(self._queue, self._stop_event),
                        name=f"pwd-recovery-{idx + 1}",
                        daemon=True,
                    )
                    t.start()
                    self._workers.append(t)
                self._running = True

            next_seq = self._seq_counter + 1
            job = RecoveryDispatchJob(
                seq=next_seq,
                email=normalized,
                enqueued_mono=time.monotonic(),
            )
            try:
                self._queue.put_nowait(job)
            except queue.Full:
                return False, None

            self._seq_counter = next_seq
            self._latest_seq_by_email[normalized] = next_seq
            if len(self._latest_seq_by_email) > 4096:
                oldest_key = next(iter(self._latest_seq_by_email))
                self._latest_seq_by_email.pop(oldest_key, None)
            self._pending_jobs += 1
            return True, next_seq

    def _is_superseded(self, job: RecoveryDispatchJob) -> bool:
        with self._state_lock:
            return job.seq < self._latest_seq_by_email.get(job.email, 0)

    def _worker_loop(self, q: queue.Queue, stop_ev: Event) -> None:
        while not (stop_ev.is_set() and q.empty()):
            try:
                job: RecoveryDispatchJob = q.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self._process_job(job)
            finally:
                q.task_done()
                with self._idle_cond:
                    if self._pending_jobs > 0:
                        self._pending_jobs -= 1
                    if self._pending_jobs == 0:
                        self._idle_cond.notify_all()

    def _process_job(self, job: RecoveryDispatchJob) -> None:
        try:
            delay_s = float(getattr(self, "_test_worker_delay_seconds", 0.0) or 0.0)
            if delay_s > 0:
                time.sleep(delay_s)

            if (time.monotonic() - job.enqueued_mono) > self._effective_max_age():
                logger.info(f"Dropped stale queued password recovery job seq={job.seq}.")
                return

            if self._is_superseded(job):
                logger.info(f"Skipped superseded password recovery job seq={job.seq} prior to token issuance.")
                return

            if SessionLocal is None:
                logger.warning("Password recovery worker aborted: SessionLocal unavailable.")
                return

            from backend.app.services.auth_service import auth_service

            worker_db = SessionLocal()
            try:
                issued = auth_service.issue_password_reset_token(worker_db, job.email)
            finally:
                worker_db.close()

            if issued is None:
                return

            _uid, user_email, full_name, raw_token, token_id = issued

            if self._is_superseded(job):
                rev_db = SessionLocal()
                try:
                    auth_service.revoke_reset_token_by_id(rev_db, token_id)
                finally:
                    rev_db.close()
                logger.info(f"Revoked token ID={token_id} because newer recovery job queued prior to SMTP.")
                return

            dispatch = email_service.send_password_reset_email(
                to_email=user_email,
                recipient_name=full_name,
                raw_token=raw_token,
                expires_minutes=int(settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
            )
            if not dispatch.sent:
                rev_db = SessionLocal()
                try:
                    auth_service.revoke_reset_token_by_id(rev_db, token_id)
                finally:
                    rev_db.close()
        except Exception as exc:
            logger.warning(f"Password recovery background worker exception ({type(exc).__name__}).")


password_recovery_dispatcher = PasswordRecoveryDispatcher()
