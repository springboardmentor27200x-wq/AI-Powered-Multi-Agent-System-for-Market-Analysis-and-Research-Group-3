"""Typed LangGraph WorkflowState with parallel-safe reducers and ephemeral snapshot registry."""

from threading import Lock, Semaphore
from typing import Annotated, Any, Dict, List, Optional, TypedDict


def _merge_dicts(left: Optional[Dict[str, Any]], right: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    merged = dict(left or {})
    if right:
        for k, v in right.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k] = {**merged[k], **v}
            else:
                merged[k] = v
    return merged


def _append_list(left: Optional[List[Any]], right: Optional[List[Any]]) -> List[Any]:
    out = list(left or [])
    if right:
        for item in right:
            if item not in out:
                out.append(item)
    return out


class WorkflowState(TypedDict, total=False):
    workflow_id: str
    research_task_id: Optional[int]
    user_id: Optional[int]
    session_id: Optional[str]
    stock_id: int
    stock_identity: Dict[str, Any]
    analysis_period: str
    force_refresh: bool

    workflow_input_snapshot_id: Optional[str]
    snapshot_capture_time: Optional[str]
    snapshot_ref_id: Optional[str]

    agent_input_fingerprints: Annotated[Dict[str, str], _merge_dicts]
    methodology_versions: Annotated[Dict[str, str], _merge_dicts]

    fundamental_contract: Optional[Dict[str, Any]]
    technical_contract: Optional[Dict[str, Any]]
    sentiment_contract: Optional[Dict[str, Any]]
    risk_contract: Optional[Dict[str, Any]]

    agent_execution_statuses: Annotated[Dict[str, Dict[str, Any]], _merge_dicts]
    agent_result_ids: Annotated[Dict[str, Optional[int]], _merge_dicts]
    node_statuses: Annotated[Dict[str, Dict[str, Any]], _merge_dicts]

    errors: Annotated[List[str], _append_list]
    warnings: Annotated[List[str], _append_list]
    data_coverage_limitations: Annotated[Dict[str, Any], _merge_dicts]
    detected_conflicts: Annotated[List[Dict[str, Any]], _append_list]

    consolidated_report: Optional[Dict[str, Any]]
    workflow_status: str
    execution_timestamps: Annotated[Dict[str, str], _merge_dicts]

    # Internal bounded control fields (no credentials, tokens, or DB sessions)
    deadline_epoch: float
    synthesis_repair_attempts: int
    route_reason: Optional[str]


# Bounded Gemini concurrency guard across parallel specialist nodes
GEMINI_CONCURRENCY_LIMIT = 2
GEMINI_CONCURRENCY_SEMAPHORE = Semaphore(GEMINI_CONCURRENCY_LIMIT)

# In-process immutable snapshot registry keyed by opaque workflow snapshot_ref_id
_SNAPSHOT_LOCK = Lock()
_SNAPSHOT_REGISTRY: Dict[str, Dict[str, Any]] = {}


def register_workflow_snapshot(ref_id: str, snapshot_bundle: Dict[str, Any]) -> None:
    with _SNAPSHOT_LOCK:
        _SNAPSHOT_REGISTRY[ref_id] = snapshot_bundle


def get_workflow_snapshot(ref_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not ref_id:
        return None
    with _SNAPSHOT_LOCK:
        return _SNAPSHOT_REGISTRY.get(ref_id)


def get_snapshot_registry_size() -> int:
    with _SNAPSHOT_LOCK:
        return len(_SNAPSHOT_REGISTRY)


def release_workflow_snapshot(ref_id: Optional[str]) -> None:
    if not ref_id:
        return
    with _SNAPSHOT_LOCK:
        _SNAPSHOT_REGISTRY.pop(ref_id, None)
