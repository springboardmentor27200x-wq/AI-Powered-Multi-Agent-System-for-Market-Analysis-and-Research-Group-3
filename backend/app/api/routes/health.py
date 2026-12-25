from fastapi import APIRouter, Response, status
from backend.app.core.config import settings, validate_single_worker_runtime
from backend.app.db.session import check_db_connection, verify_database_schema

router = APIRouter()


@router.get("/health", summary="Public Liveness Check")
def get_health():
    db_status = check_db_connection()
    is_connected = bool(db_status.get("connected"))
    worker_state = validate_single_worker_runtime(settings)
    return {
        "status": "healthy" if is_connected else "degraded",
        "brand": settings.BRAND_NAME,
        "deployment_topology": "single-worker" if worker_state["supported"] else "unsupported-multi-worker",
        "database": {
            "connected": is_connected
        }
    }


@router.get("/ready", summary="Deployment Readiness Check (503 if DB Unreachable or Schema Incompatible)")
def get_readiness(response: Response):
    schema_status = verify_database_schema()
    is_connected = bool(schema_status.get("connected"))
    is_compatible = bool(schema_status.get("compatible"))
    worker_state = validate_single_worker_runtime(settings)
    is_ready = bool(is_connected and is_compatible and worker_state["supported"])
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ready" if is_ready else "not_ready",
        "brand": settings.BRAND_NAME,
        "deployment_topology": "single-worker" if worker_state["supported"] else "unsupported-multi-worker",
        "database": {
            "connected": is_connected,
            "schema_compatible": is_compatible,
            "schema_status": schema_status.get("status_code"),
        }
    }
