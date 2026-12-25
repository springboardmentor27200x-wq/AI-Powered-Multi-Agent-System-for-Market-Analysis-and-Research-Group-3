import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field, field_validator


VALID_DEMO_STATUSES = {"PENDING", "REVIEWED", "CONFIRMED", "CANCELLED"}


class DemoRequestCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=5, max_length=256)
    organization: str = Field(..., min_length=2, max_length=160)
    professional_role: str = Field(..., min_length=2, max_length=128)
    preferred_datetime: str = Field(..., min_length=4, max_length=64)
    timezone: str = Field(..., min_length=2, max_length=64)
    requirements: Optional[str] = Field(None, max_length=2000)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        email = v.strip().lower()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise ValueError("Please provide a valid work email address.")
        return email


class DemoRequestResponse(BaseModel):
    id: int
    full_name: str
    email: str
    organization: str
    professional_role: str
    preferred_datetime: str
    timezone: str
    requirements: Optional[str] = None
    status: str
    created_at: datetime.datetime
    updated_at: datetime.datetime

    model_config = ConfigDict(from_attributes=True)


class DemoSubmitResponse(BaseModel):
    message: str
    request_id: int
    status: str


class DemoStatusUpdateRequest(BaseModel):
    status: str = Field(..., description="PENDING, REVIEWED, CONFIRMED, or CANCELLED")

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if cleaned not in VALID_DEMO_STATUSES:
            raise ValueError(f"Invalid status. Must be one of: {', '.join(sorted(VALID_DEMO_STATUSES))}")
        return cleaned
