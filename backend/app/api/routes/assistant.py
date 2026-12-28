"""Authenticated FastAPI routes for EquityLens Context-Aware Research Copilot."""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.db import models
from backend.app.db.session import get_db
from backend.app.schemas.assistant import (
    ConversationCreateRequest,
    ConversationDetailSchema,
    ConversationSummarySchema,
    MessageCreateRequest,
)
from backend.app.services.assistant.service import (
    AssistantRateLimitError,
    ConversationNotFoundError,
    copilot_service,
)
from backend.app.services.assistant.tools import InvalidContextError, UnauthorizedContextError
from backend.app.services.provider_governance import gemini_user_scope

router = APIRouter()


@router.post(
    "/conversations",
    response_model=ConversationSummarySchema,
    status_code=status.HTTP_201_CREATED,
    summary="Create New Assistant Conversation",
)
def create_conversation(
    payload: ConversationCreateRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return copilot_service.create_conversation(db, current_user, payload)


@router.get(
    "/conversations",
    response_model=List[ConversationSummarySchema],
    summary="List Current User Assistant Conversations",
)
def list_conversations(
    limit: int = Query(25, ge=1, le=100),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return copilot_service.list_conversations(db, current_user.id, limit=limit)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailSchema,
    summary="Retrieve Conversation History and Messages",
)
def get_conversation(
    conversation_id: str,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return copilot_service.get_conversation_detail(db, current_user, conversation_id)
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except UnauthorizedContextError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))


@router.post(
    "/conversations/{conversation_id}/messages",
    summary="Submit User Message to Context-Aware Copilot",
)
def post_message(
    conversation_id: str,
    payload: MessageCreateRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        with gemini_user_scope(current_user):
            return copilot_service.send_message(db, current_user, conversation_id, payload)
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvalidContextError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except UnauthorizedContextError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except AssistantRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))


@router.delete(
    "/conversations/{conversation_id}",
    summary="Delete Owned Assistant Conversation",
)
def delete_conversation(
    conversation_id: str,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        deleted = copilot_service.delete_conversation(db, current_user, conversation_id)
        return {"status": "DELETED", "conversation_uid": conversation_id, "deleted": deleted}
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except UnauthorizedContextError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
