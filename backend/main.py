"""Multi-Agent Stock Research Analyst: Milestone 1, 2 & 3 Backend.

Run:  python -m uvicorn main:app --reload --port 8000
Needs: pip install fastapi uvicorn sqlalchemy "pydantic[email]" PyJWT bcrypt yfinance pandas numpy langgraph langchain-core google-genai
For PostgreSQL also: pip install psycopg2-binary   and set DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/dbname
"""
import hashlib
import json
import os
import random
import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal

import bcrypt
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy import (JSON, DateTime, ForeignKey, String, Text, UniqueConstraint,
                        create_engine, func, inspect, select)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from multi_agent_graph import REQUIRED_AGENTS, research_graph


# ======================= Settings =======================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
from dotenv import load_dotenv
load_dotenv(os.path.join(BASE_DIR, '.env'))
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'stock_research_v2.db')}")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me-32-bytes-minimum")
# Synthetic sample prices are OFF by default: a research report must never be built on invented data.
# For an offline demo set ALLOW_SAMPLE_FALLBACK=true (the report will then be clearly labelled as SAMPLE data).
ALLOW_SAMPLE_FALLBACK = os.getenv("ALLOW_SAMPLE_FALLBACK", "false").lower() == "true"
# Unauthenticated password reset lets anyone take over any account, so it is disabled unless explicitly enabled (local dev only).
ENABLE_DEV_PASSWORD_RESET = os.getenv("ENABLE_DEV_PASSWORD_RESET", "false").lower() == "true"

# ======================= Database =======================
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def now():
    return datetime.now(timezone.utc)


# ---- The six tables from the project brief ----
class User(Base):
    __tablename__ = "users"
    user_id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    task_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    ticker: Mapped[str] = mapped_column(String(20))
    market: Mapped[str] = mapped_column(String(20))
    requested_period: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentResult(Base):
    __tablename__ = "agent_results"
    result_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id"))
    agent_name: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20))
    output_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SourceDocument(Base):
    __tablename__ = "source_documents"
    source_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id"))
    source_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(500))
    source_url: Mapped[str] = mapped_column(String(1000))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    content_hash: Mapped[str] = mapped_column(String(64))


class ResearchReport(Base):
    __tablename__ = "research_reports"
    report_id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.task_id"))
    report_content: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    limitations: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (UniqueConstraint("user_id", "ticker"),)
    saved_stock_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    ticker: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


Base.metadata.create_all(bind=engine)


# ======================= Security (bcrypt + JWT) =======================
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def create_token(user_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=8)
    return jwt.encode({"sub": str(user_id), "exp": exp}, SECRET_KEY, algorithm="HS256")


def decode_token(token: str) -> int | None:
    try:
        return int(jwt.decode(token, SECRET_KEY, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


bearer = HTTPBearer(auto_error=False)


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                 db: Session = Depends(get_db)) -> User:
    user_id = decode_token(cred.credentials) if cred else None
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(401, "Please log in again")
    return user


# ======================= Request validation (Pydantic) =======================
class RegisterIn(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email")
    @classmethod
    def lower_email(cls, v):
        return v.lower()

    @field_validator("password")
    @classmethod
    def strong_password(cls, v):
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        if len(v) > 72:
            raise ValueError("Password must be 72 characters or fewer")
        if not re.search(r"[A-Z]", v):
            raise ValueError("Password needs an uppercase letter")
        if not re.search(r"[a-z]", v):
            raise ValueError("Password needs a lowercase letter")
        if not re.search(r"\d", v):
            raise ValueError("Password needs a number")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordIn(BaseModel):
    new_password: str

    @field_validator("new_password")
    @classmethod
    def strong_new_password(cls, v):
        # Reuse the same rules as registration
        return RegisterIn(email="x@example.com", password=v).password


class UserOut(BaseModel):
    user_id: int
    email: str
    created_at: datetime
    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ResearchIn(BaseModel):
    ticker: str
    market: Literal["US", "NSE", "BSE"] = "US"
    period: Literal["1mo", "3mo", "6mo", "1y"] = "1y"

    @field_validator("ticker")
    @classmethod
    def clean_ticker(cls, v):
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-&]{0,14}", v):
            raise ValueError("Enter a valid ticker such as AAPL, TCS or RELIANCE")
        return v


class WatchlistIn(BaseModel):
    ticker: str

    @field_validator("ticker")
    @classmethod
    def clean_wl_ticker(cls, v):
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-&]{0,14}", v):
            raise ValueError("Enter a valid ticker")
        return v


# ======================= Market data validation =======================
FIELDS = ["open", "high", "low", "close", "volume"]


def validate_ohlcv(rows: list[dict]) -> dict:
    issues, seen, bad_rows = [], set(), set()

    def flag(i, row, check, message):
        issues.append({"row": i, "date": row.get("date"), "check": check, "severity": "error", "message": message})
        bad_rows.add(i)

    for i, r in enumerate(rows, start=1):
        d = r.get("date")
        try:
            datetime.strptime(str(d), "%Y-%m-%d")
        except ValueError:
            flag(i, r, "invalid_date", f"'{d}' is not a valid YYYY-MM-DD date")
        if d in seen:
            flag(i, r, "duplicate_date", f"Date {d} appears more than once")
        seen.add(d)
        missing = [f for f in FIELDS if r.get(f) is None]
        if missing:
            flag(i, r, "missing_value", f"Missing: {', '.join(missing)}")
            continue
        if min(r["open"], r["high"], r["low"], r["close"]) <= 0:
            flag(i, r, "non_positive_price", "Prices must be greater than 0")
        if r["volume"] < 0:
            flag(i, r, "negative_volume", "Volume cannot be negative")
        if r["high"] < r["low"]:
            flag(i, r, "high_below_low", f"High ({r['high']}) is below low ({r['low']})")
        elif not (r["low"] <= r["open"] <= r["high"] and r["low"] <= r["close"] <= r["high"]):
            flag(i, r, "price_outside_range", "Open/close must sit between low and high")

    summary = {}
    for it in issues:
        summary[it["check"]] = summary.get(it["check"], 0) + 1
    return {"total_rows": len(rows), "valid_rows": len(rows) - len(bad_rows),
            "invalid_rows": sorted(bad_rows), "issues": issues, "summary": summary}


SAMPLE_ROWS = [
    {"date": "2026-11-02", "open": 100.0, "high": 104.0, "low": 99.0, "close": 103.0, "volume": 120000},
    {"date": "2026-11-03", "open": 103.0, "high": 105.5, "low": 102.0, "close": 105.0, "volume": 98000},
    {"date": "2026-11-03", "open": 105.0, "high": 106.0, "low": 104.0, "close": 105.5, "volume": 91000},
    {"date": "2026-11-04", "open": 105.5, "high": 107.0, "low": 104.5, "close": None, "volume": 87000},
    {"date": "2026-11-05", "open": 106.0, "high": 101.0, "low": 108.0, "close": 107.0, "volume": 110000},
    {"date": "2026-11-06", "open": 107.0, "high": 109.0, "low": 106.0, "close": 112.0, "volume": 95000},
    {"date": "2026-11-09", "open": 108.0, "high": 110.0, "low": 107.0, "close": 109.0, "volume": -500},
    {"date": "2026-11-10", "open": 109.0, "high": 111.0, "low": 108.0, "close": 110.5, "volume": 102000},
]

# ======================= Stock universe =======================
UNIVERSE = [
    {"ticker": "AAPL", "name": "Apple Inc.", "market": "US", "sector": "Technology"},
    {"ticker": "MSFT", "name": "Microsoft Corporation", "market": "US", "sector": "Technology"},
    {"ticker": "GOOGL", "name": "Alphabet Inc.", "market": "US", "sector": "Technology"},
    {"ticker": "AMZN", "name": "Amazon.com Inc.", "market": "US", "sector": "Consumer"},
    {"ticker": "NVDA", "name": "NVIDIA Corporation", "market": "US", "sector": "Technology"},
    {"ticker": "TSLA", "name": "Tesla Inc.", "market": "US", "sector": "Automotive"},
    {"ticker": "JPM", "name": "JPMorgan Chase & Co.", "market": "US", "sector": "Banking"},
    {"ticker": "RELIANCE", "name": "Reliance Industries", "market": "NSE", "sector": "Energy"},
    {"ticker": "TCS", "name": "Tata Consultancy Services", "market": "NSE", "sector": "IT Services"},
    {"ticker": "INFY", "name": "Infosys", "market": "NSE", "sector": "IT Services"},
    {"ticker": "HDFCBANK", "name": "HDFC Bank", "market": "NSE", "sector": "Banking"},
    {"ticker": "ICICIBANK", "name": "ICICI Bank", "market": "NSE", "sector": "Banking"},
    {"ticker": "ITC", "name": "ITC Limited", "market": "NSE", "sector": "Consumer Goods"},
    {"ticker": "SBIN", "name": "State Bank of India", "market": "NSE", "sector": "Banking"},
    {"ticker": "LT", "name": "Larsen & Toubro", "market": "NSE", "sector": "Engineering"},
]

# ======================= Market data =======================
SUFFIX = {"US": "", "NSE": ".NS", "BSE": ".BO"}
DAYS = {"1mo": 21, "3mo": 63, "6mo": 126, "1y": 252}


def _num(x, as_int=False):
    if x is None or x != x:
        return None
    return int(x) if as_int else round(float(x), 2)


def fetch_live(sym: str, period: str) -> list[dict]:
    import yfinance as yf
    df = yf.Ticker(sym).history(period=period, auto_adjust=False, timeout=10)
    if df is None or df.empty:
        raise ValueError("no data returned for this ticker")
    return [{"date": idx.strftime("%Y-%m-%d"), "open": _num(r["Open"]), "high": _num(r["High"]),
             "low": _num(r["Low"]), "close": _num(r["Close"]), "volume": _num(r["Volume"], True)}
            for idx, r in df.iterrows()]


def sample_rows(sym: str, period: str) -> list[dict]:
    rnd = random.Random(int(hashlib.md5(sym.encode()).hexdigest()[:8], 16))
    price, days, d = rnd.uniform(60, 600), [], date.today()
    while len(days) < DAYS[period]:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    rows = []
    for d in reversed(days):
        o = price
        c = o * (1 + rnd.gauss(0.0004, 0.013))
        h = max(o, c) * (1 + abs(rnd.gauss(0, 0.006)))
        l = min(o, c) * (1 - abs(rnd.gauss(0, 0.006)))
        rows.append({"date": d.isoformat(), "open": round(o, 2), "high": round(h, 2), "low": round(l, 2),
                     "close": round(c, 2), "volume": int(rnd.uniform(5e5, 5e6))})
        price = c
    return rows


def fetch_market_data(ticker: str, market: str, period: str):
    sym = ticker + SUFFIX[market]
    retrieved = datetime.now(timezone.utc).isoformat()
    try:
        return fetch_live(sym, period), {"name": "Yahoo Finance (yfinance)", "live": True, "symbol": sym,
                                         "url": f"https://finance.yahoo.com/quote/{sym}", "retrieved_at": retrieved}
    except Exception as e:
        if not ALLOW_SAMPLE_FALLBACK:
            raise
        return sample_rows(sym, period), {
            "name": "Built-in sample generator", "live": False, "symbol": sym, "url": "local://sample",
            "retrieved_at": retrieved, "note": f"Live fetch failed ({type(e).__name__}: {e}). Showing sample data."}


def _parse_optional_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    except ValueError:
        return None

# ======================= App and routes =======================
app = FastAPI(title="Stock Research Analyst API")
from features_router import router as features_router
app.include_router(features_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://multi-agent-stock-research-app.vercel.app",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.post("/api/auth/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists")
    db.refresh(user)
    return {"access_token": create_token(user.user_id), "user": user}


@app.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": create_token(user.user_id), "user": user}


@app.post("/api/auth/reset-password")
def reset_password(body: RegisterIn, db: Session = Depends(get_db)):
    """DEV ONLY. Anyone who knows an email could reset that account, so this is off unless ENABLE_DEV_PASSWORD_RESET=true."""
    if not ENABLE_DEV_PASSWORD_RESET:
        raise HTTPException(403, "Password reset is disabled. Log in and use change-password instead.")
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user:
        raise HTTPException(404, "No account found with this email")
    user.password_hash = hash_password(body.password)
    db.commit()
    return {"message": "Password updated successfully. Please log in."}


@app.post("/api/auth/change-password")
def change_password(body: ChangePasswordIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"message": "Password updated successfully."}


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


EXCHANGES = {
    "NSI": "NSE",
    "BSE": "BSE",
    "NMS": "US",
    "NYQ": "US",
    "NGM": "US",
    "NCM": "US",
    "ASE": "US",
}


@app.get("/api/universe")
def stock_universe(q: str = "", user: User = Depends(current_user)):
    if not q.strip():
        return UNIVERSE
    try:
        import yfinance as yf
        quotes = yf.Search(q.strip(), max_results=15).quotes
    except Exception as e:
        raise HTTPException(502, f"Company search failed: {e}")
    return [
        {
            "ticker": x["symbol"].removesuffix(".NS").removesuffix(".BO"),
            "name": x.get("longname") or x.get("shortname") or x["symbol"],
            "market": EXCHANGES[x["exchange"]],
        }
        for x in quotes
        if x.get("symbol") and x.get("exchange") in EXCHANGES
    ]


@app.post("/api/research")
def research(body: ResearchIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Fetch market data -> validate -> run LangGraph Supervisor & 4 Agents -> generate & persist ResearchReport."""
    log = []

    def step(name, status, detail):
        log.append({"step": name, "status": status, "detail": detail})

    task = ResearchTask(user_id=user.user_id, ticker=body.ticker, market=body.market,
                        requested_period=body.period, status="running")
    db.add(task)
    db.commit()
    db.refresh(task)

    def finish(status):
        task.status, task.completed_at = status, datetime.now(timezone.utc)
        db.commit()

    step("Request accepted", "ok", f"{body.ticker} · {body.market} · {body.period}")
    try:
        rows, source = fetch_market_data(body.ticker, body.market, body.period)
    except Exception as e:
        finish("failed")
        raise HTTPException(502, f"Could not fetch market data: {e}")
    step("Fetched OHLCV data", "ok" if source["live"] else "warn",
         f"{len(rows)} rows from {source['name']}" + ("" if source["live"] else " (live fetch unavailable)"))

    report = validate_ohlcv(rows)
    bad = set(report["invalid_rows"])
    clean = [r for i, r in enumerate(rows, 1) if i not in bad]
    if not bad:
        step("Data quality check", "ok", "No missing values, duplicate dates or inconsistent prices")
    else:
        found = ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in report["summary"].items())
        step("Data quality check", "warn", f"{len(bad)} of {len(rows)} rows removed: {found}")
    if not clean:
        finish("failed")
        raise HTTPException(422, "Every row failed validation, so there is nothing to show")

    # ---- Run Milestone 3 LangGraph Supervisor + 4 Agents + Report Agent ----
    sym = source["symbol"]
    try:
        final_state = research_graph.invoke({
            "ticker": body.ticker,
            "symbol": sym,
            "market": body.market,
            "period": body.period,
            "source_meta": source,
            "clean_rows": clean,
            "fundamental": None,
            "technical": None,
            "news": None,
            "risk": None,
            "retry_counts": {agent: 0 for agent in REQUIRED_AGENTS},
            "errors": {},
            "conflicts": [],
            "source_documents": [],
            "execution_trace": [],
            "final_report": None,
        })
    except Exception as e:
        finish("failed")
        raise HTTPException(500, f"LangGraph Supervisor workflow failed: {e}")

    agents_out = {
        "fundamental": final_state["fundamental"],
        "technical": final_state["technical"],
        "news": final_state["news"],
        "risk": final_state["risk"],
    }
    consolidated_report = final_state["final_report"]
    conflicts = final_state.get("conflicts", [])

    # A report built on synthetic prices must say so, loudly.
    if not source["live"]:
        consolidated_report["limitations"].insert(
            0, "SAMPLE (synthetic) price data was used because the live provider failed. These are NOT real market prices.")

    # ---- Persist everything in ONE transaction: either the whole research task is saved, or none of it ----
    try:
        db.add(SourceDocument(
            task_id=task.task_id,
            source_type="market_data",
            title=f"{source['symbol']} OHLCV {body.period}",
            source_url=source["url"],
            retrieved_at=datetime.fromisoformat(source["retrieved_at"]),
            content_hash=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
        ))
        for agent_name in REQUIRED_AGENTS:
            res_obj = agents_out[agent_name] or {}
            db.add(AgentResult(
                task_id=task.task_id,
                agent_name=agent_name,
                status=res_obj.get("status", "unknown"),
                output_json=res_obj,
                error_message=final_state.get("errors", {}).get(agent_name),
            ))
        for doc in final_state.get("source_documents", []):
            db.add(SourceDocument(
                task_id=task.task_id,
                source_type=doc["source_type"],
                title=doc["title"],
                source_url=doc["source_url"],
                published_at=_parse_optional_dt(doc.get("published_at")),
                retrieved_at=_parse_optional_dt(doc.get("retrieved_at")) or datetime.now(timezone.utc),
                content_hash=doc["content_hash"],
            ))
        db.add(ResearchReport(
            task_id=task.task_id,
            report_content=json.dumps(consolidated_report, default=str),
            summary=consolidated_report["ai_interpretation"]["executive_summary"],
            limitations="\n".join(consolidated_report["limitations"]),
        ))
        db.commit()
    except Exception as e:
        db.rollback()
        finish("failed")
        raise HTTPException(500, f"Saving research results failed: {e}")

    finish("completed")
    step("Supervisor validation", "warn" if conflicts else "ok",
         f"Validated 4 agents; {len(conflicts)} conflict(s) flagged")
    step("Saved to database", "ok",
         f"research_tasks #{task.task_id}, 4 agent_results, source_documents & research_reports")
    step("Research report generated", "ok",
         f"Stance: {consolidated_report['stance']} (score: {consolidated_report['composite_score']})")

    return {
        "task_id": task.task_id,
        "ticker": body.ticker,
        "market": body.market,
        "period": body.period,
        "source": source,
        "rows": clean,
        "removed_rows": len(bad),
        "report": report,
        "log": log,
        "agents": agents_out,
        "conflicts": conflicts,
        "execution_trace": final_state.get("execution_trace", []),
        "research_report": consolidated_report,
    }


@app.get("/api/research/history")
def research_history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    tasks = db.scalars(select(ResearchTask).where(ResearchTask.user_id == user.user_id, ResearchTask.status == "completed")
                       .order_by(ResearchTask.task_id.desc()).limit(40)).all()
    seen, out = set(), []
    for t in tasks:
        if (t.ticker, t.market) not in seen:
            seen.add((t.ticker, t.market))
            out.append({"ticker": t.ticker, "market": t.market, "period": t.requested_period, "created_at": t.created_at})
    return out[:8]


@app.get("/api/research/reports")
def saved_reports(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(
        select(ResearchReport, ResearchTask)
        .join(ResearchTask, ResearchReport.task_id == ResearchTask.task_id)
        .where(ResearchTask.user_id == user.user_id)
        .order_by(ResearchReport.report_id.desc())
        .limit(15)
    ).all()
    return [
        {
            "report_id": rep.report_id,
            "task_id": task.task_id,
            "ticker": task.ticker,
            "market": task.market,
            "summary": rep.summary,
            "created_at": rep.created_at,
            "report": json.loads(rep.report_content),
        }
        for rep, task in rows
    ]


@app.get("/api/watchlist")
def get_watchlist(db: Session = Depends(get_db), user: User = Depends(current_user)):
    items = db.scalars(
        select(SavedStock).where(SavedStock.user_id == user.user_id).order_by(SavedStock.saved_stock_id.desc())
    ).all()
    return [{"saved_stock_id": i.saved_stock_id, "ticker": i.ticker, "created_at": i.created_at} for i in items]


@app.post("/api/watchlist", status_code=201)
def add_watchlist(body: WatchlistIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    existing = db.scalar(select(SavedStock).where(SavedStock.user_id == user.user_id, SavedStock.ticker == body.ticker))
    if existing:
        return {"saved_stock_id": existing.saved_stock_id, "ticker": existing.ticker, "message": "Already in watchlist"}
    item = SavedStock(user_id=user.user_id, ticker=body.ticker)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"saved_stock_id": item.saved_stock_id, "ticker": item.ticker, "message": "Saved to watchlist"}


@app.delete("/api/watchlist/{ticker}")
def delete_watchlist(ticker: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = db.scalar(
        select(SavedStock).where(SavedStock.user_id == user.user_id, SavedStock.ticker == ticker.strip().upper())
    )
    if not item:
        raise HTTPException(404, "Ticker not found in watchlist")
    db.delete(item)
    db.commit()
    return {"message": f"Removed {ticker.upper()} from watchlist"}


@app.get("/api/db/schema")
def db_schema(db: Session = Depends(get_db), user: User = Depends(current_user)):
    insp, tables = inspect(engine), []
    for t in Base.metadata.sorted_tables:
        count = db.scalar(select(func.count()).select_from(t))
        tables.append({"name": t.name, "row_count": count,
                       "columns": [c["name"] for c in insp.get_columns(t.name)]})
    return {"database": engine.dialect.name, "tables": tables}


@app.get("/api/validation/demo")
def validation_demo():
    return {"rows": SAMPLE_ROWS, "report": validate_ohlcv(SAMPLE_ROWS)}

from agents import get_peer_comparison

@app.get("/api/peers/{ticker}")
def peers_endpoint(ticker: str, market: str = "NSE"):
    try:
        return {"ticker": ticker.upper(), "market": market.upper(), "peers": get_peer_comparison(ticker, market)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
