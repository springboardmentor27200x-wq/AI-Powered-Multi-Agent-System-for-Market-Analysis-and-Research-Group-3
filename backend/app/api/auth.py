from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db.database import get_db
from app.models.models import User
from app.security import (
    hash_password,
    verify_password,
    create_access_token
)

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)


class UserSignup(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


def normalize_email(email: str) -> str:
    return email.strip().lower()


@router.post("/signup", status_code=201)
def signup(
    request: UserSignup,
    db: Session = Depends(get_db)
):
    email = normalize_email(request.email)

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email is already registered."
        )

    user = User(
        email=email,
        password_hash=hash_password(request.password)
    )

    db.add(user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Email is already registered."
        )

    db.refresh(user)

    return {
        "message": "Account created successfully.",
        "user_id": user.user_id,
        "email": user.email
    }


@router.post("/login")
def login(
    request: UserLogin,
    db: Session = Depends(get_db)
):
    email = normalize_email(request.email)

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        request.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    token = create_access_token(user.user_id)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.user_id,
        "email": user.email
    }