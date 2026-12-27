from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session, joinedload
from backend.app.api.deps import get_client_host, get_current_user, verify_origin
from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import get_db
from backend.app.schemas.auth import (
    AuthResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    GenericMessageResponse,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserResponse,
)
from backend.app.services.auth_service import auth_service, rate_limiter
from backend.app.services.email_service import email_service, password_recovery_dispatcher

router = APIRouter(prefix="/auth", tags=["Authentication"])

CAPACITY_REACHED_MESSAGE = (
    "EquityLens has reached its current registration capacity. "
    "Please contact the administrator for access. Existing users can continue to sign in."
)


def _set_auth_cookies(response: Response, raw_token: str, csrf_token: str) -> None:
    max_age = settings.SESSION_EXPIRE_HOURS * 3600
    response.set_cookie(
        key=settings.AUTH_SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=max_age,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        path="/"
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        path="/"
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=settings.AUTH_SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/")


@router.get("/access-policy", summary="Public Access & Registration Mode")
def get_access_policy(db: Session = Depends(get_db)):
    public_enabled = bool(settings.PUBLIC_REGISTRATION_ENABLED and not settings.ACADEMIC_DEMO_MODE)
    capacity_reached = auth_service.is_registration_capacity_reached(db) if public_enabled else False
    return {
        "public_registration_enabled": public_enabled,
        "academic_demo_mode": bool(settings.ACADEMIC_DEMO_MODE),
        "registration_capacity_reached": capacity_reached,
        "registration_open": bool(public_enabled and not capacity_reached),
    }


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register New User",
    dependencies=[Depends(verify_origin)],
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    if not settings.PUBLIC_REGISTRATION_ENABLED or settings.ACADEMIC_DEMO_MODE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-service public registration is restricted under current demonstration governance policy. Contact an administrator.",
        )

    if auth_service.is_registration_capacity_reached(db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=CAPACITY_REACHED_MESSAGE,
        )

    client_host = get_client_host(request)
    reg_ip_key = f"register_ip:{client_host}"
    reg_window = settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
    if rate_limiter.is_limited(reg_ip_key, max_attempts=10, window_seconds=reg_window):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts from this address. Please wait before trying again.",
        )

    if not payload.accepted_terms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must accept the Privacy Policy and Terms of Use to register."
        )

    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passwords do not match."
        )

    try:
        user = auth_service.register_user(
            db=db,
            full_name=payload.full_name,
            email=payload.email,
            password=payload.password,
            organization=payload.organization,
            professional_role=payload.professional_role
        )
        rate_limiter.record_attempt(reg_ip_key, reg_window)
    except ValueError as e:
        msg = str(e)
        if msg == "REGISTRATION_CAPACITY_REACHED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=CAPACITY_REACHED_MESSAGE,
            )
        if msg == "EMAIL_EXISTS":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to complete registration with this email address. Please sign in or verify your details."
            )
        if msg.startswith("PASSWORD_WEAK:"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=msg.split("PASSWORD_WEAK:", 1)[1]
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid registration input.")

    return AuthResponse(
        message="Account created successfully. Please sign in.",
        user=UserResponse.model_validate(user)
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Sign In",
    dependencies=[Depends(verify_origin)],
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    client_host = get_client_host(request)

    user, raw_token, csrf_token, err_code = auth_service.authenticate_and_create_session(
        db=db,
        email=payload.email,
        password=payload.password,
        client_host=client_host
    )

    if err_code == "RATE_LIMITED":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Please wait a few minutes before trying again."
        )

    if err_code in ("INVALID_CREDENTIALS", "ACCOUNT_DISABLED") or not user or not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    # Eager load last_selected_stock for workspace hydration
    user_loaded = (
        db.query(models.User)
        .options(joinedload(models.User.last_selected_stock))
        .filter(models.User.id == user.id)
        .first()
    )

    _set_auth_cookies(response, raw_token, csrf_token)
    return AuthResponse(
        message="Signed in successfully.",
        user=UserResponse.model_validate(user_loaded or user),
        csrf_token=csrf_token
    )


@router.post("/logout", summary="Sign Out and Revoke Session")
def logout(
    request: Request,
    response: Response,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    raw_token = request.cookies.get(settings.AUTH_SESSION_COOKIE_NAME)
    if raw_token:
        auth_service.revoke_session_by_raw_token(db, raw_token)
    _clear_auth_cookies(response)
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=UserResponse, summary="Get Current Authenticated User")
def get_me(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_loaded = (
        db.query(models.User)
        .options(joinedload(models.User.last_selected_stock))
        .filter(models.User.id == current_user.id)
        .first()
    )
    return UserResponse.model_validate(user_loaded or current_user)


@router.patch("/me", response_model=UserResponse, summary="Update Own Profile")
def update_me(
    payload: ProfileUpdateRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    current_user.full_name = payload.full_name
    current_user.organization = payload.organization.strip() if payload.organization and payload.organization.strip() else None
    current_user.professional_role = payload.professional_role.strip() if payload.professional_role and payload.professional_role.strip() else None
    db.commit()
    db.refresh(current_user)

    user_loaded = (
        db.query(models.User)
        .options(joinedload(models.User.last_selected_stock))
        .filter(models.User.id == current_user.id)
        .first()
    )
    return UserResponse.model_validate(user_loaded or current_user)


@router.post(
    "/forgot-password",
    response_model=GenericMessageResponse,
    summary="Request Single-Use Password Reset Link",
    dependencies=[Depends(verify_origin)],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"

    client_host = get_client_host(request)
    reset_window = 900  # 15 minutes
    ip_key = f"pwd_reset_ip:{client_host}"
    acct_key = f"pwd_reset_acct:{payload.email}"

    if rate_limiter.is_limited(ip_key, max_attempts=5, window_seconds=reset_window) or rate_limiter.is_limited(
        acct_key, max_attempts=3, window_seconds=reset_window
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password reset requests. Please wait 15 minutes before trying again.",
        )

    rate_limiter.record_attempt(ip_key, reset_window)
    rate_limiter.record_attempt(acct_key, reset_window)

    if not settings.PASSWORD_RESET_ENABLED or not email_service.is_operational():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset email delivery is currently unavailable on this environment. Please contact an administrator.",
        )

    accepted, _seq = password_recovery_dispatcher.enqueue(payload.email)
    if not accepted:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password recovery requests are temporarily at capacity. Please wait briefly and try again.",
            headers={"Retry-After": "30"},
        )

    return GenericMessageResponse(
        message="If an active account matches that email address, you will receive password reset instructions."
    )


@router.post(
    "/reset-password",
    response_model=GenericMessageResponse,
    summary="Complete Password Reset Using Single-Use Token",
    dependencies=[Depends(verify_origin)],
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"

    client_host = get_client_host(request)
    ip_key = f"pwd_reset_verify_ip:{client_host}"
    verify_window = 900
    if rate_limiter.is_limited(ip_key, max_attempts=10, window_seconds=verify_window):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many reset verification attempts from this network. Please wait before trying again.",
        )
    rate_limiter.record_attempt(ip_key, verify_window)

    try:
        auth_service.reset_password_with_token(
            db=db,
            raw_token=payload.token,
            new_password=payload.new_password,
            confirm_password=payload.confirm_password,
        )
    except ValueError as exc:
        msg = str(exc)
        if msg == "PASSWORD_MISMATCH":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Passwords do not match.")
        if msg.startswith("PASSWORD_WEAK:"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg.split("PASSWORD_WEAK:", 1)[1])
        if msg == "PASSWORD_REUSE":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must differ from your current password.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link is invalid, expired, or has already been used. Please request a new reset link.",
        )

    _clear_auth_cookies(response)
    return GenericMessageResponse(
        message="Your password has been reset successfully. Please sign in with your new password."
    )


@router.post(
    "/change-password",
    response_model=GenericMessageResponse,
    summary="Change Authenticated User Password",
)
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        auth_service.change_authenticated_password(
            db=db,
            user_id=current_user.id,
            current_password=payload.current_password,
            new_password=payload.new_password,
            confirm_password=payload.confirm_password,
        )
    except ValueError as exc:
        msg = str(exc)
        if msg == "RATE_LIMITED":
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incorrect current-password attempts. Please wait before trying again.",
            )
        if msg == "INVALID_CURRENT_PASSWORD":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )
        if msg == "PASSWORD_MISMATCH":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New passwords do not match.")
        if msg.startswith("PASSWORD_WEAK:"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg.split("PASSWORD_WEAK:", 1)[1])
        if msg == "PASSWORD_REUSE":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must differ from your current password.",
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unable to change password.")

    _clear_auth_cookies(response)
    return GenericMessageResponse(
        message="Password updated successfully. All sessions have been signed out; please sign in again."
    )
