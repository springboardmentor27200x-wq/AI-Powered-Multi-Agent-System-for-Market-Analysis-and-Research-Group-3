from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.db.database import SessionLocal
from app.db.models import ActivityEvent, AdminNotification, LoginSession, SystemSetting, User
from app.dependencies import get_current_user
from app.schemas.auth import Token, UserCreate, UserLogin, UserOut

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/register", response_model=UserOut)
def register_user(user: UserCreate, db: Session = Depends(get_db)):
    registration_setting = db.query(SystemSetting).filter(SystemSetting.key == "user_registration_enabled").first()
    if registration_setting and registration_setting.value is False:
        raise HTTPException(status_code=403, detail="New user registration is temporarily disabled")
    existing_user = db.query(User).filter((User.email == user.email) | (User.username == user.username)).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Username or email already registered")

    new_user = User(
        email=user.email,
        username=user.username,
        password_hash=hash_password(user.password),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    db.add(AdminNotification(
        title="New user registration",
        description=f"User {new_user.username} registered a new account.",
        severity="info",
    ))
    db.commit()
    return UserOut(id=new_user.id, email=new_user.email, username=new_user.username)


@router.post("/login", response_model=Token)
def login_user(user: UserLogin, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.username == user.username).first()
    if not db_user or not verify_password(user.password, db_user.password_hash):
        db.add(ActivityEvent(event_type="failed_login", target=user.username, status="failed",
                             metadata_json={"authentication": "user"}))
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    if not db_user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is inactive")

    db.add(LoginSession(user_id=db_user.id))
    db.add(ActivityEvent(user_id=db_user.id, event_type="login", target=db_user.username, status="success"))
    db.commit()
    access_token = create_access_token(subject=db_user.username, role="user")
    return Token(access_token=access_token)


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut(id=current_user.id, email=current_user.email, username=current_user.username)


@router.post("/logout")
def logout_user(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = (db.query(LoginSession).filter(
        LoginSession.user_id == current_user.id,
        LoginSession.is_active == True,
        LoginSession.admin_id == None,
    ).order_by(LoginSession.logged_in_at.desc()).first())
    if session:
        session.is_active = False
        session.logged_out_at = datetime.now(timezone.utc)
    db.add(ActivityEvent(user_id=current_user.id, event_type="logout", target=current_user.username, status="success"))
    db.commit()
    return {"status": "logged_out"}
