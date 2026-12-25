"""Authentication request/response models."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.models import Market, Period

PASSWORD_MIN = 10
PASSWORD_MAX = 128


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)
    full_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=PASSWORD_MAX)


class UpdateMeRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    market_pref: Market | None = None
    default_period: Period | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> "UpdateMeRequest":
        if (
            self.full_name is None
            and self.market_pref is None
            and self.default_period is None
        ):
            raise ValueError("Provide at least one field to update")
        return self


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    new_password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str | None
    market_pref: Market
    default_period: Period
    created_at: datetime
