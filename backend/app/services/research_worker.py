"""Drain persisted tasks and recover unfinished graphs when the API restarts."""

import hashlib
import logging
import tempfile
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from time import monotonic

from sqlalchemy import select, text

from app.db import get_sessionmaker
from app.models import ResearchTask, TaskStatus, utcnow
from app.services.rate_limit import purge_expired
from app.services.research_queue import OPEN, visible_tasks
from app.services.supervisor import compile_workflow

logger = logging.getLogger(__name__)
MAX_RECOVERY_ATTEMPTS = 3


@contextmanager
def task_lock(db, task_id):
    # The lock lives on a separate connection/file and is released on process death.
    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        yield db.scalar(text("SELECT pg_try_advisory_xact_lock(73152, :id)"), {"id": task_id})
    else:
        import fcntl

        database = str(Path(bind.url.database).resolve())
        key = hashlib.sha256(database.encode()).hexdigest()
        # SQLite uses one workflow writer per database.
        with (Path(tempfile.gettempdir()) / f"stock-research-{key}.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
            else:
                yield True


class ResearchWorker:
    def __init__(self, settings):
        self.invoke = compile_workflow(settings)
        self.wake = Event()
        self.stopping = Event()
        self.settings = settings
        count = 1 if settings.is_sqlite else settings.research_workers
        self.threads = [
            Thread(target=self.run, args=(i == 0,), name=f"research-worker-{i}", daemon=True)
            for i in range(count)
        ]

    def start(self):
        for thread in self.threads:
            thread.start()

    def drain(self):
        sessions = get_sessionmaker()
        with sessions() as db:
            task_ids = db.scalars(
                select(ResearchTask.id)
                .where(ResearchTask.status.in_(OPEN), visible_tasks(self.settings.provider_mode))
                .order_by(ResearchTask.id)
                .limit(self.settings.research_queue_limit)
            ).all()
        for task_id in task_ids:
            if self.stopping.is_set():
                return
            with sessions() as lock_db, task_lock(lock_db, task_id) as acquired:
                if not acquired:
                    continue
                with sessions() as db:
                    task = db.get(ResearchTask, task_id)
                    if task is None or task.status not in OPEN:
                        continue
                    task.status = TaskStatus.RUNNING
                    db.commit()
                try:
                    self.invoke({"task_id": task_id})
                except Exception as exc:
                    logger.exception("Task %s interrupted; recording recovery attempt", task_id)
                    with sessions() as db:
                        task = db.get(ResearchTask, task_id)
                        if task is None or task.status not in OPEN:
                            continue
                        task.recovery_attempts = (task.recovery_attempts or 0) + 1
                        if task.recovery_attempts >= MAX_RECOVERY_ATTEMPTS:
                            task.status = TaskStatus.FAILED
                            task.error_message = (
                                "Research worker failed repeatedly: "
                                f"{type(exc).__name__}."
                            )
                            task.completed_at = utcnow()
                        db.commit()

    def run(self, clean_windows: bool):
        next_cleanup = 0
        while not self.stopping.is_set():
            self.wake.clear()
            try:
                self.drain()
                if clean_windows and monotonic() >= next_cleanup:
                    with get_sessionmaker()() as db:
                        purge_expired(db)
                    next_cleanup = monotonic() + 300
            except Exception:
                logger.exception("Research worker interrupted; retrying from checkpoints")
            self.wake.wait(timeout=2)

    def stop(self):
        self.stopping.set()
        self.wake.set()
        for thread in self.threads:
            thread.join()
