import json
import logging
import os
import re
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import psycopg
from psycopg.errors import UniqueViolation

from .agents import (
    build_fundamental_output,
    build_news_output,
    build_risk_output,
    build_technical_output,
)
from .database import (
    get_connection,
    get_pending_predictions,
    get_research_preferences,
    get_research_report,
    get_research_history,
    get_user_anomalies,
    get_user_evidence,
    get_user_predictions,
    get_user_relationships,
    get_user_scenarios,
    get_user_timeline,
    get_saved_stocks,
    initialize_database,
    persist_agent_failure,
    persist_agent_results,
    persist_research_run,
    remove_saved_stock,
    save_prediction_evaluation,
    save_research_preferences,
    save_simulation_scenario,
    save_stock,
)
from .intelligence import evaluate_directional_signal
from .market_data import MarketDataError, fetch_market_data, search_stocks
from .schemas import (
    AgentBase,
    AnomalyEvent,
    EvidenceRecord,
    FundamentalOutput,
    NewsOutput,
    PredictionHistoryItem,
    RelationshipEdge,
    ResearchPreferences,
    ResearchHistoryItem,
    ResearchReport,
    RiskOutput,
    SavedStock,
    ScenarioInput,
    ScenarioOutput,
    StockSearchResponse,
    SymbolInput,
    TimelineEvent,
    TechnicalOutput,
)
from .security import (
    create_session_token,
    hash_password,
    hash_session_token,
    verify_password,
    verify_session_token,
)
from .supervisor import research_graph, scenario_graph

SESSION_COOKIE = "stock_research_session"
SESSION_DAYS = 7
JWT_SECRET_ENV = "JWT_SECRET_KEY"
SECURE_COOKIE = os.environ.get("COOKIE_SECURE", "false").lower() in {
    "1",
    "true",
    "yes",
}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _configured_cors_origins() -> list[str]:
    configured = os.environ.get("CORS_ALLOWED_ORIGINS")
    if configured is None:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    origins = [origin.strip().rstrip("/") for origin in configured.split(",")]
    origins = [origin for origin in origins if origin]
    if not origins or "*" in origins:
        raise ValueError(
            "CORS_ALLOWED_ORIGINS must contain explicit origins; wildcards are not "
            "allowed when credentials are enabled"
        )
    return origins


@asynccontextmanager
async def lifespan(_: FastAPI):
    _jwt_secret_key()
    initialize_database()
    yield


app = FastAPI(title="stockResearch API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_configured_cors_origins(),
    allow_credentials=True,
    allow_methods=["DELETE", "GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
    expose_headers=["Server-Timing"],
)


@app.middleware("http")
async def add_server_timing(request: Request, call_next):
    started_at = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started_at) * 1000
    response.headers["Server-Timing"] = f"app;dur={elapsed_ms:.2f}"
    return response


logger = logging.getLogger(__name__)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    from fastapi.responses import JSONResponse

    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


def _jwt_secret_key() -> bytes:
    secret_key = os.environ.get(JWT_SECRET_ENV, "")
    if len(secret_key.encode("utf-8")) < 32:
        raise RuntimeError(
            f"{JWT_SECRET_ENV} must be configured with at least 32 bytes"
        )
    return secret_key.encode("utf-8")


def create_session(user_id: int, response: Response) -> None:
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    token = create_session_token(
        user_id, int(expires_at.timestamp()), _jwt_secret_key()
    )
    with get_connection() as connection:
        connection.execute(
            "DELETE FROM auth_sessions WHERE expires_at <= ?",
            (datetime.now(timezone.utc).isoformat(),),
        )
        connection.execute(
            "INSERT INTO auth_sessions (user_id, token_hash, expires_at) "
            "VALUES (?, ?, ?)",
            (user_id, hash_session_token(token), expires_at.isoformat()),
        )
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        secure=SECURE_COOKIE,
        samesite=_session_cookie_samesite(),
        max_age=SESSION_DAYS * 24 * 60 * 60,
        path="/",
    )


def _session_cookie_samesite() -> str:
    return "none" if SECURE_COOKIE else "lax"


def get_session_user(request: Request) -> dict:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        )
    claims = verify_session_token(token, _jwt_secret_key())
    if claims is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token"
        )
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT users.user_id, users.email
            FROM auth_sessions
            JOIN users ON users.user_id = auth_sessions.user_id
            WHERE auth_sessions.token_hash = ?
              AND auth_sessions.expires_at > ?
            """,
            (hash_session_token(token), datetime.now(timezone.utc).isoformat()),
        ).fetchone()
    if row is None or str(row["user_id"]) != claims["sub"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired"
        )
    return {"id": row["user_id"], "email": row["email"]}


def _validated_symbol(symbol: str) -> str:
    normalized_symbol = symbol.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.^=-]{1,15}", normalized_symbol):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Enter a valid ticker symbol",
        )
    return normalized_symbol


def _prediction_item(row: dict) -> PredictionHistoryItem:
    snapshot = json.loads(row["snapshot_json"]) if row.get("snapshot_json") else {}
    return PredictionHistoryItem(
        prediction_id=row["prediction_id"],
        symbol=row["symbol"],
        signal=row["signal"],
        signal_date=row["signal_date"],
        baseline_price=row["baseline_price"],
        horizon_sessions=row["horizon_sessions"],
        created_at=str(row["created_at"]),
        actual_date=row.get("actual_date"),
        actual_price=row.get("actual_price"),
        actual_return=row.get("actual_return"),
        direction_correct=(
            bool(row["direction_correct"])
            if row.get("direction_correct") is not None else None
        ),
        evaluated_at=(
            str(row["evaluated_at"]) if row.get("evaluated_at") else None
        ),
        evaluation_status=(
            "evaluated"
            if row.get("actual_date")
            else "pending"
            if row["signal"] in {"Bullish", "Bearish"}
            else "not_directional"
        ),
        market_condition=snapshot.get("market_condition", "unavailable"),
        risk_level=snapshot.get("risk_level"),
    )


def _run_agent(
    payload: SymbolInput,
    request: Request,
    builder: Callable[[dict], AgentBase],
) -> AgentBase:
    user = get_session_user(request)
    symbol = _validated_symbol(payload.symbol)
    try:
        market_data = fetch_market_data(symbol)
    except MarketDataError as error:
        agent_names = {
            build_fundamental_output: "fundamental",
            build_technical_output: "technical",
            build_news_output: "news_sentiment",
            build_risk_output: "risk",
        }
        persist_agent_failure(
            user_id=user["id"],
            ticker=symbol,
            agent_name=agent_names[builder],
            error_message=str(error),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error
    output = builder(market_data)
    persist_agent_results(
        user_id=user["id"],
        ticker=output.symbol,
        market=market_data.get("exchange", ""),
        outputs=[output],
    )
    return output


@app.get("/api/health")
def health() -> dict:
    try:
        with get_connection() as connection:
            connection.execute("SELECT 1")
    except (sqlite3.Error, psycopg.Error) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from error
    return {"status": "ok", "database": "ok"}


@app.get("/api/stocks/search", response_model=StockSearchResponse)
def stock_search(
    request: Request,
    q: str = Query(min_length=1, max_length=80),
) -> StockSearchResponse:
    get_session_user(request)
    query = q.strip()
    if not query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Enter a company name or ticker to search",
        )
    try:
        results = search_stocks(query)
    except MarketDataError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error
    return StockSearchResponse(query=query, results=results)


@app.post("/api/agents/fundamental", response_model=FundamentalOutput)
def fundamental_agent(payload: SymbolInput, request: Request) -> FundamentalOutput:
    return _run_agent(payload, request, build_fundamental_output)


@app.post("/api/agents/technical", response_model=TechnicalOutput)
def technical_agent(payload: SymbolInput, request: Request) -> TechnicalOutput:
    return _run_agent(payload, request, build_technical_output)


@app.post("/api/agents/news", response_model=NewsOutput)
@app.post("/api/agents/news-sentiment", response_model=NewsOutput)
def news_agent(payload: SymbolInput, request: Request) -> NewsOutput:
    return _run_agent(payload, request, build_news_output)


@app.post("/api/agents/risk", response_model=RiskOutput)
def risk_agent(payload: SymbolInput, request: Request) -> RiskOutput:
    return _run_agent(payload, request, build_risk_output)


@app.post("/api/research", response_model=ResearchReport)
def supervised_research(payload: SymbolInput, request: Request) -> ResearchReport:
    user = get_session_user(request)
    symbol = _validated_symbol(payload.symbol)
    try:
        market_data = fetch_market_data(symbol)
    except MarketDataError as error:
        persist_agent_failure(
            user_id=user["id"],
            ticker=symbol,
            agent_name="supervisor",
            error_message=str(error),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error

    try:
        state = research_graph.invoke({"data": market_data})
    except (RuntimeError, ArithmeticError, KeyError, TypeError, ValueError) as error:
        persist_agent_failure(
            user_id=user["id"],
            ticker=symbol,
            agent_name="supervisor",
            error_message=str(error),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Research workflow failed: {error}",
        ) from error

    outputs = [
        state["fundamental"],
        state["technical"],
        state["news"],
        state["risk"],
        state["anomalies"],
        state["relationships"],
        state["evidence"],
        state["signal_accountability"],
    ]
    report = state["report"]
    task_id = persist_research_run(
        user_id=user["id"],
        ticker=symbol,
        market=market_data.get("exchange", ""),
        outputs=outputs,
        report=report,
    )
    return report.model_copy(update={"task_id": task_id})


@app.get("/api/anomalies", response_model=list[AnomalyEvent])
def anomaly_history(
    request: Request,
    symbol: str | None = Query(default=None, min_length=1, max_length=15),
) -> list[AnomalyEvent]:
    user = get_session_user(request)
    normalized_symbol = _validated_symbol(symbol) if symbol else None
    return [
        AnomalyEvent(**item)
        for item in get_user_anomalies(user["id"], normalized_symbol)
    ]


@app.get("/api/relationships/{symbol}", response_model=list[RelationshipEdge])
def relationship_history(symbol: str, request: Request) -> list[RelationshipEdge]:
    user = get_session_user(request)
    normalized_symbol = _validated_symbol(symbol)
    return [
        RelationshipEdge(**item)
        for item in get_user_relationships(user["id"], normalized_symbol)
    ]


@app.post("/api/scenarios/{symbol}", response_model=ScenarioOutput)
def run_scenario(
    symbol: str, payload: ScenarioInput, request: Request
) -> ScenarioOutput:
    user = get_session_user(request)
    normalized_symbol = _validated_symbol(symbol)
    try:
        market_data = fetch_market_data(normalized_symbol)
    except MarketDataError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(error),
        ) from error
    try:
        scenario_state = scenario_graph.invoke(
            {"data": market_data, "inputs": payload}
        )
    except (RuntimeError, ArithmeticError, KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Scenario calculation failed: {error}",
        ) from error
    output = scenario_state["output"]
    scenario_id = save_simulation_scenario(
        user_id=user["id"],
        symbol=normalized_symbol,
        scenario_name=payload.name,
        baseline={
            "price": market_data["price"],
            "market_cap": market_data.get("market_cap"),
            "financial_history": market_data.get("financial_history", []),
            "as_of": market_data["as_of"],
        },
        inputs=payload.model_dump(mode="json"),
        output=output.model_dump(mode="json"),
    )
    return output.model_copy(update={"scenario_id": scenario_id})


@app.get("/api/scenarios")
def scenario_history(
    request: Request,
    symbol: str | None = Query(default=None, min_length=1, max_length=15),
) -> list[dict]:
    user = get_session_user(request)
    normalized_symbol = _validated_symbol(symbol) if symbol else None
    return get_user_scenarios(user["id"], normalized_symbol)


@app.get("/api/research/evidence/{task_id}", response_model=list[EvidenceRecord])
def research_evidence(task_id: int, request: Request) -> list[EvidenceRecord]:
    user = get_session_user(request)
    records = get_user_evidence(user["id"], task_id)
    if records is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research evidence not found",
        )
    return [EvidenceRecord(**record) for record in records]


@app.get("/api/timeline/{symbol}", response_model=list[TimelineEvent])
def company_timeline(symbol: str, request: Request) -> list[TimelineEvent]:
    user = get_session_user(request)
    normalized_symbol = _validated_symbol(symbol)
    return [
        TimelineEvent(**event)
        for event in get_user_timeline(user["id"], normalized_symbol)
    ]


@app.get("/api/predictions", response_model=list[PredictionHistoryItem])
def prediction_history(request: Request) -> list[PredictionHistoryItem]:
    user = get_session_user(request)
    return [_prediction_item(row) for row in get_user_predictions(user["id"])]


@app.post(
    "/api/predictions/evaluate",
    response_model=list[PredictionHistoryItem],
)
def evaluate_predictions(
    payload: SymbolInput, request: Request
) -> list[PredictionHistoryItem]:
    user = get_session_user(request)
    symbol = _validated_symbol(payload.symbol)
    pending = get_pending_predictions(user["id"], symbol)
    if not pending:
        return [
            _prediction_item(row)
            for row in get_user_predictions(user["id"])
            if row["symbol"] == symbol
        ]
    try:
        market_data = fetch_market_data(symbol)
    except MarketDataError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Unable to evaluate historical signals: {error}",
        ) from error
    latest_date = market_data.get("latest_price_date")
    if latest_date and (datetime.now(timezone.utc).date() - date.fromisoformat(latest_date)).days > 7:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Signal evaluation was withheld because the latest available market data is stale.",
        )
    for prediction in pending:
        evaluation = evaluate_directional_signal(
            prediction["signal"],
            prediction["baseline_price"],
            prediction["signal_date"],
            market_data["dates"],
            market_data["closes"],
            prediction["horizon_sessions"],
        )
        if evaluation:
            actual_index = market_data["dates"].index(evaluation["actual_date"])
            evaluation["actual_price"] = market_data["closes"][actual_index]
            save_prediction_evaluation(prediction["prediction_id"], evaluation)
    return [
        _prediction_item(row)
        for row in get_user_predictions(user["id"])
        if row["symbol"] == symbol
    ]


@app.get("/api/preferences", response_model=ResearchPreferences)
def research_preferences(request: Request) -> ResearchPreferences:
    user = get_session_user(request)
    return get_research_preferences(user["id"])


@app.put("/api/preferences", response_model=ResearchPreferences)
def update_research_preferences(
    payload: ResearchPreferences, request: Request
) -> ResearchPreferences:
    user = get_session_user(request)
    symbols = [_validated_symbol(symbol) for symbol in payload.saved_stocks]
    normalized = payload.model_copy(update={"saved_stocks": list(dict.fromkeys(symbols))})
    save_research_preferences(user["id"], normalized)
    return get_research_preferences(user["id"])


@app.get("/api/research/history", response_model=list[ResearchHistoryItem])
def research_history(
    request: Request,
    limit: int = Query(default=10, ge=1, le=50),
) -> list[ResearchHistoryItem]:
    user = get_session_user(request)
    return get_research_history(user["id"], limit)


@app.get("/api/research/reports/{task_id}", response_model=ResearchReport)
def research_report(task_id: int, request: Request) -> ResearchReport:
    user = get_session_user(request)
    report = get_research_report(user["id"], task_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research report not found",
        )
    return report


@app.get("/api/stocks/saved", response_model=list[SavedStock])
def saved_stocks(request: Request) -> list[SavedStock]:
    user = get_session_user(request)
    return get_saved_stocks(user["id"])


@app.post("/api/stocks/saved", response_model=SavedStock)
def add_saved_stock(payload: SymbolInput, request: Request) -> SavedStock:
    user = get_session_user(request)
    symbol = _validated_symbol(payload.symbol)
    return save_stock(user["id"], symbol)


@app.delete("/api/stocks/saved/{symbol}")
def delete_saved_stock(symbol: str, request: Request) -> dict:
    user = get_session_user(request)
    normalized_symbol = _validated_symbol(symbol)
    removed = remove_saved_stock(user["id"], normalized_symbol)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved stock not found",
        )
    return {"removed": True, "symbol": normalized_symbol}


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(credentials: Credentials, response: Response) -> dict:
    email = credentials.email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")

    try:
        with get_connection() as connection:
            cursor = connection.execute(
                "INSERT INTO users (email, password_hash) VALUES (?, ?) "
                "RETURNING user_id",
                (email, hash_password(credentials.password)),
            )
            user_id = cursor.fetchone()["user_id"]
    except (sqlite3.IntegrityError, UniqueViolation) as error:
        if (
            isinstance(error, UniqueViolation)
            or "UNIQUE constraint failed: users.email" in str(error)
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists",
            ) from error
        raise

    create_session(user_id, response)
    return {"user": {"id": user_id, "email": email}}


@app.post("/api/auth/login")
def login(credentials: Credentials, response: Response) -> dict:
    email = credentials.email.strip().lower()
    with get_connection() as connection:
        user = connection.execute(
            "SELECT user_id, email, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    if user is None or not verify_password(
        credentials.password, user["password_hash"]
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    create_session(user["user_id"], response)
    return {"user": {"id": user["user_id"], "email": user["email"]}}


@app.get("/api/auth/me")
def current_user(request: Request) -> dict:
    return {"user": get_session_user(request)}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with get_connection() as connection:
            connection.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?",
                (hash_session_token(token),),
            )
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=SECURE_COOKIE,
        samesite=_session_cookie_samesite(),
    )
    return {"status": "ok"}
