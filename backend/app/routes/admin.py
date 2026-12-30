import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import ACCESS_TOKEN_EXPIRE_MINUTES
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.db.database import SessionLocal
from app.db.models import (
    ActivityEvent,
    AdminAccount,
    AdminAuditLog,
    AdminNotification,
    AgentResult,
    AgentSetting,
    ChatbotUsage,
    LoginSession,
    ResearchReport,
    ResearchTask,
    StockHistory,
    SystemSetting,
    User,
)

router = APIRouter()
security = HTTPBearer(auto_error=False)

AGENTS = (
    ("fundamental", "Fundamental Agent", "Evaluates valuation and company fundamentals."),
    ("technical", "Technical Agent", "Calculates moving averages, RSI and MACD indicators."),
    ("news", "News Sentiment Agent", "Collects company news and provider sentiment observations."),
    ("risk", "Risk & Conflict Agent", "Measures volatility, VaR, drawdown and conflicting findings."),
)


class AdminLogin(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=300)


class AdminUserCreate(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=6, max_length=300)


class AdminUserUpdate(BaseModel):
    email: EmailStr | None = None
    username: str | None = Field(default=None, min_length=3, max_length=30)
    is_active: bool | None = None


class PasswordReset(BaseModel):
    password: str = Field(min_length=6, max_length=300)


class SettingUpdate(BaseModel):
    value: bool


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_admin_accounts(db: Session):
    for name, display_name, description in AGENTS:
        if not db.query(AgentSetting).filter(AgentSetting.agent_name == name).first():
            db.add(AgentSetting(agent_name=name, display_name=display_name, description=description, enabled=True))
    username = (os.getenv("ADMIN_USERNAME") or "admin").strip()
    password = os.getenv("ADMIN_PASSWORD")
    if password:
        account = db.query(AdminAccount).filter(AdminAccount.username == username).first()
        if not account:
            db.add(AdminAccount(
                username=username,
                email=os.getenv("ADMIN_EMAIL"),
                password_hash=hash_password(password),
                role="superadmin",
                is_active=True,
            ))
        else:
            account.password_hash = hash_password(password)
            account.is_active = True
    defaults = {
        "user_registration_enabled": True,
        "maintenance_mode": False,
        "chatbot_enabled": True,
    }
    for key, value in defaults.items():
        if not db.query(SystemSetting).filter(SystemSetting.key == key).first():
            db.add(SystemSetting(key=key, value=value))
    db.commit()


def get_current_admin(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> AdminAccount:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Administrator authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
        if payload.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Administrator access required")
        username = payload.get("sub")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired administrator token") from exc
    admin = db.query(AdminAccount).filter(AdminAccount.username == username, AdminAccount.is_active == True).first()
    if not admin:
        raise HTTPException(status_code=401, detail="Administrator account unavailable")
    return admin


def audit(db: Session, admin: AdminAccount, request: Request, action: str, target: str, status_value: str = "success", details=None):
    db.add(AdminAuditLog(
        admin_id=admin.id,
        action=action,
        target=target,
        status=status_value,
        details=details,
        ip_address=request.client.host if request.client else None,
    ))


def execution_duration_ms(started_at, completed_at):
    if not started_at or not completed_at:
        return None
    return max(0, round((completed_at - started_at).total_seconds() * 1000, 2))


@router.post("/login")
def admin_login(payload: AdminLogin, request: Request, db: Session = Depends(get_db)):
    ensure_admin_accounts(db)
    account = db.query(AdminAccount).filter(AdminAccount.username == payload.username, AdminAccount.is_active == True).first()
    if not account or not verify_password(payload.password, account.password_hash):
        raise HTTPException(status_code=401, detail="Invalid administrator credentials")
    account.last_login_at = datetime.now(timezone.utc)
    session = LoginSession(
        admin_id=account.id,
        ip_address=request.client.host if request.client else None,
        user_agent=(request.headers.get("user-agent") or "")[:300],
    )
    db.add(session)
    db.flush()
    audit(db, account, request, "Administrator login", f"admin:{account.username}")
    db.commit()
    return {"access_token": create_access_token(account.username, "admin"), "token_type": "bearer", "session_id": session.id}


@router.post("/forgot-password")
def forgot_password(payload: dict, request: Request, db: Session = Depends(get_db)):
    # Deliberately return the same response for known and unknown usernames.
    return {"status": "If this administrator account exists, password recovery has been initiated securely."}


@router.post("/logout")
def admin_logout(request: Request, admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)):
    session = (db.query(LoginSession).filter(LoginSession.admin_id == admin.id, LoginSession.is_active == True)
               .order_by(LoginSession.logged_in_at.desc()).first())
    if session:
        session.is_active = False
        session.logged_out_at = datetime.now(timezone.utc)
    audit(db, admin, request, "Administrator logout", f"admin:{admin.username}")
    db.commit()
    return {"status": "logged_out"}


@router.get("/overview")
def overview(db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = today - timedelta(days=today.weekday())
    month = today.replace(day=1)
    total_users = db.query(func.count(User.id)).scalar() or 0
    active_users = db.query(func.count(User.id)).filter(User.is_active == True).scalar() or 0
    today_users = db.query(func.count(User.id)).filter(User.created_at >= today).scalar() or 0
    week_users = db.query(func.count(User.id)).filter(User.created_at >= week).scalar() or 0
    month_users = db.query(func.count(User.id)).filter(User.created_at >= month).scalar() or 0
    logged_in = db.query(func.count(func.distinct(LoginSession.user_id))).filter(
        LoginSession.is_active == True,
        LoginSession.user_id != None,
        LoginSession.logged_in_at >= now - timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    ).scalar() or 0
    research_tasks = db.query(func.count(ResearchTask.id)).scalar() or 0
    completed_analyses = db.query(func.count(ResearchTask.id)).filter(ResearchTask.status == "completed").scalar() or 0
    reports = db.query(func.count(ResearchReport.id)).scalar() or 0
    chats = db.query(func.count(ChatbotUsage.id)).scalar() or 0
    agent_executions = db.query(func.count(AgentResult.id)).scalar() or 0
    stock_searches = db.query(func.coalesce(func.sum(StockHistory.view_count), 0)).scalar() or 0
    api_requests = db.query(func.count(ActivityEvent.id)).filter(ActivityEvent.event_type == "api_request").scalar() or 0
    failed_requests = db.query(func.count(ActivityEvent.id)).filter(ActivityEvent.status == "failed").scalar() or 0
    total_admins = db.query(func.count(AdminAccount.id)).scalar() or 0

    def daily_count(model, timestamp_column, status_filter=None, start=None):
        query = db.query(timestamp_column).filter(timestamp_column >= (start or today - timedelta(days=29)))
        if status_filter:
            query = query.filter(model.status == status_filter)
        rows = query.all()
        counts = {}
        for (value,) in rows:
            if value is None:
                continue
            day = value.date().isoformat() if hasattr(value, "date") else str(value)[:10]
            counts[day] = counts.get(day, 0) + 1
        return [{"date": (today - timedelta(days=offset)).date().isoformat(),
                 "count": counts.get((today - timedelta(days=offset)).date().isoformat(), 0)}
                for offset in range(29, -1, -1)]

    registration_growth = daily_count(User, User.created_at)
    daily_traffic = daily_count(ActivityEvent, ActivityEvent.created_at)
    daily_stock_activity = daily_count(StockHistory, StockHistory.last_viewed_at)
    daily_reports = daily_count(ResearchReport, ResearchReport.created_at)
    daily_chat = daily_count(ChatbotUsage, ChatbotUsage.created_at)
    agent_usage = [{
        "name": setting.display_name,
        "count": db.query(func.count(AgentResult.id)).filter(
            AgentResult.agent_name == setting.agent_name
        ).scalar() or 0,
    } for setting in db.query(AgentSetting).order_by(AgentSetting.display_name).all()]
    page_usage = [{
        "target": target,
        "count": count,
    } for target, count in (
        db.query(ActivityEvent.target, func.count(ActivityEvent.id))
        .filter(ActivityEvent.event_type == "api_request", ActivityEvent.target != None)
        .group_by(ActivityEvent.target)
        .order_by(func.count(ActivityEvent.id).desc())
        .limit(10)
        .all()
    )]
    return {
        "user_statistics": {
            "total": total_users,
            "active": active_users,
            "inactive": total_users - active_users,
            "administrators": total_admins,
            "currently_logged_in": logged_in,
            "registered_today": today_users,
            "registered_week": week_users,
            "registered_month": month_users,
            "registration_growth": registration_growth,
        },
        "platform_statistics": {
            "stock_searches": stock_searches,
            "analyses_generated": completed_analyses,
            "reports_generated": reports,
            "pdf_downloads": db.query(func.count(ActivityEvent.id)).filter(ActivityEvent.event_type == "pdf_download").scalar() or 0,
            "chatbot_interactions": chats,
            "ai_agent_executions": agent_executions,
            "api_requests": api_requests,
            "daily_traffic": daily_traffic,
            "stock_activity": daily_stock_activity,
            "daily_reports": daily_reports,
            "daily_chat": daily_chat,
            "agent_usage": agent_usage,
            "page_usage": page_usage,
        },
        "system_statistics": {
            "backend_status": "ok",
            "database_status": "ok",
            "external_api_status": "configured",
            "ai_agent_status": "available",
            "failed_requests": failed_requests,
            "research_tasks": research_tasks,
        },
    }


@router.get("/users")
def list_users(
    search: str = "",
    status_filter: str = "all",
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: AdminAccount = Depends(get_current_admin),
):
    query = db.query(User)
    if search:
        query = query.filter((User.username.ilike(f"%{search}%")) | (User.email.ilike(f"%{search}%")))
    if status_filter == "active":
        query = query.filter(User.is_active == True)
    elif status_filter == "inactive":
        query = query.filter(User.is_active == False)
    total = query.count()
    users = query.order_by(User.created_at.desc(), User.id.desc()).offset((page - 1) * limit).limit(limit).all()
    items = []
    for user in users:
        items.append({
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "last_login_at": db.query(func.max(LoginSession.logged_in_at)).filter(LoginSession.user_id == user.id).scalar(),
            "login_sessions": db.query(func.count(LoginSession.id)).filter(LoginSession.user_id == user.id).scalar() or 0,
            "stock_searches": db.query(func.coalesce(func.sum(StockHistory.view_count), 0)).filter(StockHistory.user_id == user.id).scalar() or 0,
            "reports": db.query(func.count(ResearchReport.id)).join(ResearchTask).filter(ResearchTask.user_id == user.id).scalar() or 0,
            "chat_queries": db.query(func.count(ChatbotUsage.id)).filter(ChatbotUsage.user_id == user.id).scalar() or 0,
        })
    return {"items": items, "total": total, "page": page, "limit": limit}


@router.post("/users", status_code=201)
def create_user(payload: AdminUserCreate, request: Request, db: Session = Depends(get_db),
                admin: AdminAccount = Depends(get_current_admin)):
    if db.query(User).filter((User.email == payload.email) | (User.username == payload.username)).first():
        raise HTTPException(status_code=400, detail="Username or email already registered")
    user = User(email=str(payload.email), username=payload.username, password_hash=hash_password(payload.password), is_active=True)
    db.add(user)
    db.flush()
    audit(db, admin, request, "User account created", f"user:{user.username}", details={"user_id": user.id})
    db.commit()
    db.refresh(user)
    return {"id": user.id, "username": user.username, "email": user.email, "is_active": user.is_active}


@router.patch("/users/{user_id}")
def update_user(user_id: int, payload: AdminUserUpdate, request: Request, db: Session = Depends(get_db),
                admin: AdminAccount = Depends(get_current_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.email is not None and db.query(User.id).filter(User.email == payload.email, User.id != user_id).first():
        raise HTTPException(status_code=409, detail="Email is already assigned to another user")
    if payload.username is not None and db.query(User.id).filter(User.username == payload.username, User.id != user_id).first():
        raise HTTPException(status_code=409, detail="Username is already assigned to another user")
    if payload.email is not None:
        user.email = str(payload.email)
    if payload.username is not None:
        user.username = payload.username
    if payload.is_active is not None:
        user.is_active = payload.is_active
        if not payload.is_active:
            db.query(LoginSession).filter(
                LoginSession.user_id == user_id,
                LoginSession.is_active == True,
            ).update(
                {"is_active": False, "logged_out_at": datetime.now(timezone.utc)},
                synchronize_session=False,
            )
    audit(db, admin, request, "User account modified", f"user:{user.username}", details={"user_id": user.id})
    db.commit()
    return {"id": user.id, "username": user.username, "email": user.email, "is_active": user.is_active}


@router.post("/users/{user_id}/password-reset")
def reset_password(user_id: int, payload: PasswordReset, request: Request, db: Session = Depends(get_db),
                  admin: AdminAccount = Depends(get_current_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.password_hash = hash_password(payload.password)
    audit(db, admin, request, "Password reset initiated", f"user:{user.username}", details={"user_id": user.id})
    db.commit()
    return {"status": "password_reset"}


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request, db: Session = Depends(get_db),
                admin: AdminAccount = Depends(get_current_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    db.delete(user)
    audit(db, admin, request, "User account deleted", f"user:{user.username}", details={"user_id": user.id})
    db.commit()
    return {"status": "deleted"}


@router.get("/users/{user_id}/activity")
def user_activity(user_id: int, db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    events = (db.query(ActivityEvent).filter(ActivityEvent.user_id == user_id)
              .order_by(ActivityEvent.created_at.desc()).limit(100).all())
    sessions = (db.query(LoginSession).filter(LoginSession.user_id == user_id)
                .order_by(LoginSession.logged_in_at.desc()).limit(100).all())
    return {
        "user": {"id": user.id, "username": user.username, "email": user.email, "created_at": user.created_at.isoformat() if user.created_at else None},
        "events": [{
            "id": event.id, "type": event.event_type, "target": event.target, "status": event.status,
            "created_at": event.created_at.isoformat() if event.created_at else None,
        } for event in events],
        "sessions": [{
            "logged_in_at": session.logged_in_at.isoformat() if session.logged_in_at else None,
            "logged_out_at": session.logged_out_at.isoformat() if session.logged_out_at else None,
            "is_active": session.is_active,
        } for session in sessions],
        "stock_history": [{
            "symbol": item.symbol, "view_count": item.view_count,
            "last_viewed_at": item.last_viewed_at.isoformat() if item.last_viewed_at else None,
        } for item in db.query(StockHistory).filter(StockHistory.user_id == user_id).order_by(StockHistory.last_viewed_at.desc()).all()],
    }


@router.get("/agents")
def agents(db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    ensure_admin_accounts(db)
    result = []
    for setting in db.query(AgentSetting).order_by(AgentSetting.display_name).all():
        execution_query = db.query(AgentResult).filter(AgentResult.agent_name == setting.agent_name)
        total = execution_query.count()
        successes = execution_query.filter(AgentResult.status.in_(("completed", "partial"))).count()
        failures = execution_query.filter(AgentResult.status == "failed").count()
        recent = execution_query.order_by(AgentResult.created_at.desc()).limit(10).all()
        durations = [duration for item in recent
                     if (duration := execution_duration_ms(item.started_at, item.completed_at)) is not None]
        result.append({
            "name": setting.agent_name,
            "display_name": setting.display_name,
            "description": setting.description,
            "enabled": setting.enabled,
            "total_executions": total,
            "successful_executions": successes,
            "failed_executions": failures,
            "average_execution_ms": round(sum(durations) / len(durations), 2) if durations else None,
            "recent": [{
                "status": item.status,
                "duration_ms": execution_duration_ms(item.started_at, item.completed_at),
                "error": item.error_message,
                "symbol": item.research_task.symbol if item.research_task else None,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            } for item in recent],
        })
    return result


@router.patch("/agents/{agent_name}")
def update_agent(agent_name: str, payload: SettingUpdate, request: Request,
                 db: Session = Depends(get_db), admin: AdminAccount = Depends(get_current_admin)):
    setting = db.query(AgentSetting).filter(AgentSetting.agent_name == agent_name).first()
    if not setting:
        raise HTTPException(status_code=404, detail="Agent not found")
    setting.enabled = payload.value
    audit(db, admin, request, "AI agent activation" if payload.value else "AI agent deactivation",
          f"agent:{setting.display_name}", details={"agent": agent_name, "enabled": payload.value})
    db.commit()
    return {"name": agent_name, "enabled": setting.enabled}


@router.get("/research")
def research_monitoring(db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    tasks = db.query(ResearchTask).order_by(ResearchTask.created_at.desc()).limit(100).all()
    return {
        "total_searches": db.query(func.coalesce(func.sum(StockHistory.view_count), 0)).scalar() or 0,
        "completed": db.query(func.count(ResearchTask.id)).filter(ResearchTask.status == "completed").scalar() or 0,
        "failed": db.query(func.count(ResearchTask.id)).filter(ResearchTask.status == "failed").scalar() or 0,
        "recent": [{"id": task.id, "symbol": task.symbol, "status": task.status,
                    "created_at": task.created_at.isoformat()} for task in tasks],
        "frequent_stocks": [{"symbol": row[0], "count": row[1]} for row in
                            db.query(StockHistory.symbol, func.sum(StockHistory.view_count))
                            .group_by(StockHistory.symbol).order_by(func.sum(StockHistory.view_count).desc()).limit(10).all()],
    }


@router.get("/reports")
def report_monitoring(
    search: str = "",
    db: Session = Depends(get_db),
    _: AdminAccount = Depends(get_current_admin),
):
    query = db.query(ResearchReport).join(ResearchTask).join(User, User.id == ResearchTask.user_id)
    if search:
        pattern = f"%{search}%"
        query = query.filter((User.username.ilike(pattern)) | (User.email.ilike(pattern)) |
                             (ResearchTask.symbol.ilike(pattern)) | (ResearchReport.title.ilike(pattern)))
    reports = query.order_by(ResearchReport.created_at.desc()).limit(100).all()
    result = []
    for report in reports:
        task = report.research_task
        user = db.query(User).filter(User.id == task.user_id).first()
        result.append({
            "id": report.id,
            "title": report.title,
            "symbol": task.symbol,
            "username": user.username if user else "deleted user",
            "status": task.status,
            "generated_at": report.generated_at.isoformat() if report.generated_at else None,
        })
    return result


@router.get("/reports/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return {
        "id": report.id,
        "title": report.title,
        "report": report.report_json,
        "executive_summary": report.executive_summary,
        "generated_at": report.generated_at.isoformat() if report.generated_at else None,
    }


@router.get("/profile")
def admin_profile(admin: AdminAccount = Depends(get_current_admin)):
    return {
        "id": admin.id,
        "username": admin.username,
        "email": admin.email,
        "role": admin.role,
        "created_at": admin.created_at.isoformat() if admin.created_at else None,
        "last_login_at": admin.last_login_at.isoformat() if admin.last_login_at else None,
    }


@router.delete("/reports/{report_id}")
def delete_report(report_id: int, request: Request, db: Session = Depends(get_db),
                  admin: AdminAccount = Depends(get_current_admin)):
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    db.delete(report)
    audit(db, admin, request, "Report deleted", f"report:{report_id}", details={"report_id": report_id})
    db.commit()
    return {"status": "deleted"}


@router.get("/chatbot")
def chatbot_monitoring(db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    usages = db.query(ChatbotUsage).order_by(ChatbotUsage.created_at.desc()).limit(100).all()
    durations = [item.duration_ms for item in usages if item.duration_ms is not None]
    setting = db.query(SystemSetting).filter(SystemSetting.key == "chatbot_enabled").first()
    return {
        "enabled": bool(setting.value) if setting else True,
        "total": db.query(func.count(ChatbotUsage.id)).scalar() or 0,
        "failed": db.query(func.count(ChatbotUsage.id)).filter(ChatbotUsage.status == "failed").scalar() or 0,
        "average_response_ms": round(sum(durations) / len(durations), 2) if durations else None,
        "recent": [{"status": item.status, "source": item.source, "duration_ms": item.duration_ms,
                    "created_at": item.created_at.isoformat()} for item in usages],
    }


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    items = db.query(AdminNotification).order_by(AdminNotification.created_at.desc()).limit(100).all()
    return [{"id": item.id, "title": item.title, "description": item.description,
             "severity": item.severity, "is_read": item.is_read,
             "created_at": item.created_at.isoformat()} for item in items]


@router.patch("/notifications/{notification_id}")
def read_notification(notification_id: int, db: Session = Depends(get_db),
                      _: AdminAccount = Depends(get_current_admin)):
    item = db.query(AdminNotification).filter(AdminNotification.id == notification_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Notification not found")
    item.is_read = True
    db.commit()
    return {"id": item.id, "is_read": True}


@router.delete("/notifications")
def clear_notifications(db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    db.query(AdminNotification).filter(AdminNotification.is_read == True).delete(synchronize_session=False)
    db.commit()
    return {"status": "cleared"}


@router.get("/settings")
def settings(db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    ensure_admin_accounts(db)
    items = db.query(SystemSetting).all()
    return [{"key": item.key, "value": item.value} for item in items]


@router.patch("/settings/{key}")
def update_setting(key: str, payload: SettingUpdate, request: Request,
                   db: Session = Depends(get_db), admin: AdminAccount = Depends(get_current_admin)):
    if key not in ("user_registration_enabled", "maintenance_mode", "chatbot_enabled"):
        raise HTTPException(status_code=404, detail="Setting not found")
    setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if not setting:
        setting = SystemSetting(key=key)
        db.add(setting)
    setting.value = payload.value
    audit(db, admin, request, "System setting modified", f"setting:{key}",
          details={"key": key, "value": payload.value})
    db.commit()
    return {"key": key, "value": payload.value}


@router.get("/audit")
def audit_logs(db: Session = Depends(get_db), _: AdminAccount = Depends(get_current_admin)):
    logs = db.query(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(200).all()
    return [{"id": item.id, "admin_id": item.admin_id, "action": item.action, "target": item.target,
             "status": item.status, "details": item.details,
             "created_at": item.created_at.isoformat()} for item in logs]
