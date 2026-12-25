import datetime
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from backend.app.api.deps import get_client_host, verify_origin
from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import get_db
from backend.app.schemas.demo import DemoRequestCreate, DemoSubmitResponse
from backend.app.services.auth_service import rate_limiter

router = APIRouter(prefix="/demo-requests", tags=["Demo Requests"])


@router.post(
    "",
    response_model=DemoSubmitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit Demo Request",
    dependencies=[Depends(verify_origin)],
)
def submit_demo_request(
    payload: DemoRequestCreate,
    request: Request,
    db: Session = Depends(get_db)
):
    client_host = get_client_host(request)
    normalized_email = payload.email.strip().lower()
    cooldown = settings.DEMO_SPAM_COOLDOWN_SECONDS

    # Anti-spam: rate limit per client IP and per email
    ip_key = f"demo_ip:{client_host}"
    email_key = f"demo_email:{normalized_email}"

    if rate_limiter.is_limited(ip_key, max_attempts=3, window_seconds=cooldown):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many demo requests submitted from this network. Please try again later."
        )

    if rate_limiter.is_limited(email_key, max_attempts=2, window_seconds=cooldown):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="A demo request for this email was recently submitted. Please wait before submitting again."
        )

    # Duplicate DB check within recent cooldown window
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=cooldown)
    recent_dup = (
        db.query(models.DemoRequest)
        .filter(
            models.DemoRequest.email == normalized_email,
            models.DemoRequest.preferred_datetime == payload.preferred_datetime.strip(),
            models.DemoRequest.created_at >= cutoff
        )
        .first()
    )
    if recent_dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A matching demo request has already been received recently."
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    entry = models.DemoRequest(
        full_name=" ".join(payload.full_name.strip().split()),
        email=normalized_email,
        organization=" ".join(payload.organization.strip().split()),
        professional_role=" ".join(payload.professional_role.strip().split()),
        preferred_datetime=payload.preferred_datetime.strip(),
        timezone=payload.timezone.strip(),
        requirements=payload.requirements.strip() if payload.requirements and payload.requirements.strip() else None,
        status="PENDING",
        created_at=now,
        updated_at=now
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    rate_limiter.record_attempt(ip_key, cooldown)
    rate_limiter.record_attempt(email_key, cooldown)

    return DemoSubmitResponse(
        message="Your demo request has been submitted.",
        request_id=entry.id,
        status=entry.status
    )
