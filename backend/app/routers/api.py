from datetime import datetime, timezone
import json
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.agents.graph import RESEARCH_GRAPH
from app.database import get_db
from app.models import AgentResult, ResearchReport, ResearchTask, SavedStock, SourceDocument, User
from app.security import create_access_token, decode_access_token, hash_password, verify_password
from app.services.market_data import fetch_stock_bundle

router = APIRouter(prefix="/api")

class AuthReq(BaseModel):
    email: str
    password: str

class ResearchReq(BaseModel):
    ticker: str
    market: str = "US"
    period: str = "6mo"

class WatchReq(BaseModel):
    ticker: str

class PrefReq(BaseModel):
    preferred_market: str = "US"
    preferred_period: str = "6mo"

def get_current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    sub = decode_access_token(authorization.split(" ", 1)[1])
    if not sub:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = db.query(User).filter(User.user_id == int(sub)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user
@router.post("/auth/register")
def register(req: AuthReq, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    u = User(email=email, password_hash=hash_password(req.password))
    db.add(u); db.commit(); db.refresh(u)
    return {"access_token": create_access_token(str(u.user_id)), "token_type": "bearer", "user": {"id": u.user_id, "email": u.email, "preferred_market": u.preferred_market, "preferred_period": u.preferred_period}}

@router.post("/auth/login")
def login(req: AuthReq, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    u = db.query(User).filter(User.email == email).first()
    if not u or not verify_password(req.password, u.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {"access_token": create_access_token(str(u.user_id)), "token_type": "bearer", "user": {"id": u.user_id, "email": u.email, "preferred_market": u.preferred_period, "preferred_period": u.preferred_period}}

@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.user_id, "email": user.email, "preferred_market": user.preferred_market, "preferred_period": user.preferred_period}

@router.put("/preferences")
def update_prefs(req: PrefReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.preferred_market = req.preferred_market; user.preferred_period = req.preferred_period; db.commit()
    return {"preferred_market": user.preferred_market, "preferred_period": user.preferred_period}

@router.get("/watchlist")
def list_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(SavedStock).filter(SavedStock.user_id == user.user_id).order_by(SavedStock.saved_stock_id.desc()).all()
    return [{"id": r.saved_stock_id, "ticker": r.ticker} for r in rows]

@router.post("/watchlist")
def add_watchlist(req: WatchReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sym = req.ticker.strip().upper()
    ex = db.query(SavedStock).filter(SavedStock.user_id == user.user_id, SavedStock.ticker == sym).first()
    if ex: return {"id": ex.saved_stock_id, "ticker": ex.ticker}
    row = SavedStock(user_id=user.user_id, ticker=sym); db.add(row); db.commit(); db.refresh(row)
    return {"id": row.saved_stock_id, "ticker": row.ticker}

@router.delete("/watchlist/{ticker}")
def delete_watchlist(ticker: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sym = ticker.strip().upper()
    db.query(SavedStock).filter(SavedStock.user_id == user.user_id, SavedStock.ticker == sym).delete(); db.commit()
    return {"deleted": sym}

@router.post("/research/run")
def run_research(req: ResearchReq, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = ResearchTask(user_id=user.user_id, ticker=req.ticker.strip().upper(), market=req.market, requested_period=req.period, status="running")
    db.add(task); db.commit(); db.refresh(task)
    try:
        bundle = fetch_stock_bundle(req.ticker, req.market, req.period)
        state = RESEARCH_GRAPH.invoke({"bundle": bundle, "technical_out": {}, "fundamental_out": {}, "news_out": {}, "risk_out": {}, "conflicts": [], "retries": 0, "report_markdown": "", "summary": "", "limitations": ""})
        for name, payload in [("technical_agent", state["technical_out"]), ("fundamental_agent", state["fundamental_out"]), ("news_agent", state["news_out"]), ("risk_agent", state["risk_out"]), ("supervisor_agent", {"conflicts": state["conflicts"], "status": "completed"})]:
            db.add(AgentResult(task_id=task.task_id, agent_name=name, status=payload.get("status", "completed"), output_json=json.dumps(payload, default=str)))
        db.add(SourceDocument(task_id=task.task_id, source_type="market_data", title=bundle["symbol"] + " OHLCV", source_url="https://finance.yahoo.com/quote/" + bundle["symbol"], published_at=bundle["retrieved_at"], content_hash=bundle["source_meta"]["retrieved_at"][:16]))
        for n in bundle.get("news", []):
            db.add(SourceDocument(task_id=task.task_id, source_type="news", title=n.get("title", "News"), source_url=n.get("url", ""), published_at=n.get("published_at", ""), content_hash=n.get("content_hash", "")))
        rep = ResearchReport(task_id=task.task_id, report_content=state["report_markdown"], summary=state["summary"], limitations=state["limitations"])
        db.add(rep); task.status = "completed"; task.completed_at = datetime.now(timezone.utc); db.commit()
        return {"task_id": task.task_id, "status": task.status, "bundle": bundle, "agents": {"technical": state["technical_out"], "fundamental": state["fundamental_out"], "news": state["news_out"], "risk": state["risk_out"], "conflicts": state["conflicts"]}, "report": {"markdown": rep.report_content, "summary": rep.summary, "limitations": rep.limitations}}
    except Exception as exc:
        task.status = "failed"; db.add(AgentResult(task_id=task.task_id, agent_name="supervisor_agent", status="failed", output_json="{}", error_message=str(exc))); db.commit()
        raise HTTPException(status_code=400, detail=str(exc))

@router.get("/research/history")
def research_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tasks = db.query(ResearchTask).filter(ResearchTask.user_id == user.user_id).order_by(ResearchTask.task_id.desc()).limit(25).all()
    return [{"task_id": t.task_id, "ticker": t.ticker, "market": t.market, "period": t.requested_period, "status": t.status, "created_at": t.created_at.isoformat() if t.created_at else None} for t in tasks]

@router.get("/research/{task_id}")
def research_detail(task_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(ResearchTask).filter(ResearchTask.task_id == task_id, ResearchTask.user_id == user.user_id).first()
    if not task: raise HTTPException(status_code=404, detail="Task not found")
    agents = {r.agent_name: {"status": r.status, "output": json.loads(r.output_json or "{}"), "error": r.error_message} for r in task.agent_results}
    sources = [{"type": s.source_type, "title": s.title, "url": s.source_url, "published_at": s.published_at} for s in task.source_documents]
    rep = task.report
    return {"task_id": task.task_id, "ticker": task.ticker, "market": task.market, "period": task.requested_period, "status": task.status, "agents": agents, "sources": sources, "report": {"markdown": rep.report_content, "summary": rep.summary, "limitations": rep.limitations} if rep else None}
