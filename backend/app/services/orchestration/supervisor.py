"""Async/background supervisor runner coordinating LangGraph comprehensive research workflows."""

import datetime
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.services.orchestration.graph import COMPILED_RESEARCH_GRAPH
from backend.app.services.orchestration.state import release_workflow_snapshot
from backend.app.services.orchestration.workflow_persistence import (
    create_or_reuse_workflow,
    persist_workflow_snapshot_fields,
)


class ResearchSupervisorService:
    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="lg-supervisor")
        self._futures_lock = Lock()
        self._active_futures: Dict[str, Future] = {}

    @staticmethod
    def _execute_graph(initial_state: Dict[str, Any]) -> Dict[str, Any]:
        wf_id = initial_state["workflow_id"]
        try:
            final_state = COMPILED_RESEARCH_GRAPH.invoke(initial_state)
            return final_state
        except Exception as exc:
            logger.exception(f"Unhandled LangGraph error in workflow {wf_id}: {exc}")
            persist_workflow_snapshot_fields(
                wf_id,
                execution_status="FAILED",
                errors=[f"Unhandled orchestrator error ({type(exc).__name__}): {exc}"],
                completed_at=datetime.datetime.now(datetime.timezone.utc),
            )
            raise
        finally:
            release_workflow_snapshot(initial_state.get("snapshot_ref_id") or f"snapref-{wf_id}")

    def start_workflow(
        self,
        db: Session,
        stock_id: int,
        user_id: int,
        analysis_period: str = "1y",
        force_refresh: bool = False,
        idempotency_key: Optional[str] = None,
        run_sync: bool = False,
    ) -> models.WorkflowExecution:
        wf, created = create_or_reuse_workflow(
            db=db,
            stock_id=stock_id,
            user_id=user_id,
            analysis_period=analysis_period,
            force_refresh=force_refresh,
            idempotency_key=idempotency_key,
        )
        if not created:
            return wf

        initial_state: Dict[str, Any] = {
            "workflow_id": wf.workflow_id,
            "research_task_id": wf.research_task_id,
            "user_id": user_id,
            "session_id": f"user-{user_id}",
            "stock_id": stock_id,
            "stock_identity": {},
            "analysis_period": wf.analysis_period,
            "force_refresh": bool(force_refresh),
            "workflow_input_snapshot_id": None,
            "snapshot_capture_time": None,
            "snapshot_ref_id": f"snapref-{wf.workflow_id}",
            "agent_input_fingerprints": {},
            "methodology_versions": {},
            "fundamental_contract": None,
            "technical_contract": None,
            "sentiment_contract": None,
            "risk_contract": None,
            "agent_execution_statuses": {},
            "agent_result_ids": {},
            "node_statuses": {},
            "errors": [],
            "warnings": [],
            "data_coverage_limitations": {},
            "detected_conflicts": [],
            "consolidated_report": None,
            "workflow_status": "PENDING",
            "execution_timestamps": {},
            "synthesis_repair_attempts": 0,
            "route_reason": None,
        }

        if run_sync:
            self._execute_graph(initial_state)
            db.refresh(wf)
            return wf

        fut = self._executor.submit(self._execute_graph, initial_state)
        with self._futures_lock:
            self._active_futures[wf.workflow_id] = fut

        def _cleanup(_f: Future):
            with self._futures_lock:
                self._active_futures.pop(wf.workflow_id, None)

        fut.add_done_callback(_cleanup)
        return wf

    def wait_for_workflow(self, workflow_id: str, timeout: float = 30.0) -> bool:
        """Waits for an in-flight background workflow future (primarily for test assertions)."""
        with self._futures_lock:
            fut = self._active_futures.get(workflow_id)
        if fut is None:
            return True
        fut.result(timeout=timeout)
        return True


research_supervisor_service = ResearchSupervisorService()
