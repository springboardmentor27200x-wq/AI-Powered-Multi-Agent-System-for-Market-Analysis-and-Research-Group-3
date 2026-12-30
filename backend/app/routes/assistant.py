from datetime import datetime, timezone
import logging
import re
from time import perf_counter

import requests
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.core.config import AI_CHAT_API_KEY, AI_CHAT_BASE_URL, AI_CHAT_MODEL
from app.db.models import ActivityEvent, ChatbotUsage, ResearchTask, SystemSetting, User
from app.dependencies import get_current_user, get_db

router = APIRouter()
logger = logging.getLogger(__name__)


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    symbol: str | None = Field(default=None, max_length=24)
    conversation: list[ChatMessage] = Field(default_factory=list, max_length=12)


def _saved_context(db: Session, user: User, symbol: str | None):
    query = (db.query(ResearchTask).options(joinedload(ResearchTask.research_report))
             .filter(ResearchTask.user_id == user.id, ResearchTask.research_report.has()))
    if symbol:
        query = query.filter(ResearchTask.symbol.ilike(symbol.strip()))
    task = query.order_by(ResearchTask.created_at.desc(), ResearchTask.id.desc()).first()
    if task is None or not task.research_report or not task.research_report.report_json:
        return None
    return {"symbol": task.symbol, "created_at": task.created_at.isoformat(),
            "report": task.research_report.report_json}


def _local_answer(message: str, symbol: str | None, research: dict | None):
    q = message.strip().lower()
    if re.fullmatch(r"(hi|hello|hey|hey there|good morning|good afternoon|good evening|yo)[!. ]*", q):
        return "Hey! What’s on your mind? I can chat, explain a market concept, walk you through the dashboard, or help make sense of a saved stock report."
    if any(phrase in q for phrase in ("thank you", "thanks", "thx")):
        return "You’re welcome! What else can I help with?"
    if re.fullmatch(r"(bye|goodbye|see you|talk later)[!. ]*", q):
        return "Talk later! I’ll be here whenever you want to explore the dashboard or ask a question."
    if any(phrase in q for phrase in ("how are you", "how's it going", "how is it going")):
        return "Doing well and ready to help. What are you thinking about?"
    research_intent = any(phrase in q for phrase in (
        "latest research", "current research", "research status", "latest status", "current status",
        "latest report", "saved report", "agent findings", "what did the agents", "explain the report",
        "analyze this stock", "analyse this stock", "research for", "analysis for",
    ))
    mentions_context_symbol = bool(symbol and re.search(rf"(?<![a-z0-9]){re.escape(symbol.lower())}(?![a-z0-9])", q))
    if research and (research_intent or mentions_context_symbol):
        report = research["report"]
        agents = report.get("executive_report", {}).get("agent_summaries", {})
        pieces = [f"Latest saved report for {research['symbol']} ({research['created_at']}): {report.get('executive_summary', 'Summary unavailable')}"]
        for agent in agents.values():
            pieces.append(f"{agent.get('name', 'Agent')}: {agent.get('execution_status', 'unknown')}. {agent.get('summary', 'No details available')}")
        pieces.append("This answer uses saved project data only; it may not reflect current market conditions.")
        return "\n\n".join(pieces)
    guidance = (
        ("website", "Enter a ticker and date range to load price history, indicators and news. Choose Generate report to run and save the four-agent supervised research. Open a saved report to review it."),
        ("equisense ai", "EquiSense AI is this stock research dashboard. It brings together historical prices, fundamental metrics, technical indicators, company news and risk measures, then saves a supervised report from four analysis agents. Its outputs are research aids, not investment advice."),
        ("what is this site", "This is EquiSense AI, a stock research dashboard. It combines historical price data with four analysis agents covering fundamentals, technical indicators, news sentiment and risk."),
        ("dashboard", "Enter a ticker and date range to load its market history and analysis. The research panel can generate a saved report from the four existing agents."),
        ("technical analysis", "Technical analysis studies price and volume history. This site calculates moving averages, RSI, MACD, volatility, value at risk and drawdown from available provider data."),
        ("fundamental analysis", "Fundamental analysis reviews company financial measures. The fundamental agent reports available P/E, price-to-book and ROE values; missing provider inputs remain unavailable."),
        ("rsi", "RSI is a momentum indicator from 0 to 100. Values above 70 are often called overbought and below 30 oversold; these thresholds do not predict what price will do."),
        ("macd", "MACD compares short and long exponential moving averages with a signal line. Their relationship can describe momentum, but signals can lag and can conflict with other evidence."),
        ("moving average", "A moving average smooths prices over a selected number of observations. An SMA weights observations evenly; an EMA gives more weight to recent observations."),
        ("bullish", "Bullish means an indicator or view points toward rising prices; bearish points toward falling prices. They are descriptions, not guarantees or recommendations."),
        ("market sentiment", "Market sentiment describes the tone in available news or behavior. Provider coverage may be incomplete, so sentiment should be read with its article count and limitations."),
        ("stock market", "A stock market is a system for trading shares and other securities. Prices change as buyers and sellers respond to company, economic and market information."),
        ("financial ratio", "A financial ratio compares reported financial values. Interpret ratios alongside business context, peers and time periods; provider values can be stale or unavailable."),
        ("download", "Open a saved supervised report to review its findings. The report panel provides copy, print-to-PDF and Markdown download actions."),
    )
    for phrase, answer in guidance:
        if phrase in q:
            return answer
    stock_intent = research_intent or any(phrase in q for phrase in (
        "stock status", "stock analysis", "what about this stock", "how is this stock", "should i buy", "should i sell"))
    if stock_intent and symbol and research is None:
        return f"I don’t see a saved research report for {symbol} yet. If you generate one from the dashboard, I can explain the actual agent findings. I can’t see live prices from this chat."
    if any(phrase in q for phrase in ("i'm excited", "i am excited", "that's great", "that is great", "awesome", "i got the job", "i passed")):
        return "That’s great news! What are you most excited about?"
    if any(phrase in q for phrase in ("i'm sad", "i am sad", "i feel down", "rough day", "bad day", "i'm stressed", "i am stressed")):
        return "I’m sorry it’s been a rough one. Want to talk through what happened, or would you rather switch to something lighter?"
    if any(phrase in q for phrase in ("tell me a joke", "make me laugh", "joke")):
        return "Why did the stock chart bring a pencil? It wanted to draw a better conclusion. 🙂"
    return None


@router.post("/chat")
def chat(request: ChatRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    started = perf_counter()
    chatbot_setting = db.query(SystemSetting).filter(SystemSetting.key == "chatbot_enabled").first() if db is not None else None
    if chatbot_setting and chatbot_setting.value is False:
        if hasattr(db, "add"):
            db.add(ChatbotUsage(user_id=user.id, status="failed", source="disabled",
                                duration_ms=round((perf_counter() - started) * 1000),
                                error_message="Chatbot disabled by administrator"))
            db.commit()
        return {"answer": "The EquiSense chatbot is temporarily unavailable.", "source": "disabled", "retryable": False}
    research = _saved_context(db, user, request.symbol)
    provider_failed = False
    if AI_CHAT_API_KEY:
        system = ("You are EquiSense Stock Research AI Assistant. Answer questions about the website and general topics clearly and helpfully. "
                  "For stock-specific claims, use only the supplied saved research JSON. Do not claim it is live data, do not make up missing values, and say when evidence is unavailable. "
                  "Explain financial concepts educationally and do not present a personalized buy/sell recommendation. Current UTC time: "
                  f"{datetime.now(timezone.utc).isoformat()}. Saved project research JSON: {research if research else 'No matching saved report is available.'}")
        messages = [{"role": "system", "content": system}]
        messages += [{"role": turn.role, "content": turn.content} for turn in request.conversation[-10:]]
        messages.append({"role": "user", "content": request.message})
        try:
            response = requests.post(f"{AI_CHAT_BASE_URL.rstrip('/')}/chat/completions",
                                     headers={"Authorization": f"Bearer {AI_CHAT_API_KEY}",
                                              "User-Agent": "EquiSenseAI/1.0 (stock research chatbot)"},
                                     json={"model": AI_CHAT_MODEL, "messages": messages, "temperature": 0.35,
                                           "max_tokens": 512}, timeout=45)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"].strip()
            if content:
                if hasattr(db, "add"):
                    db.add(ChatbotUsage(user_id=user.id, status="success", source="ai",
                                        duration_ms=round((perf_counter() - started) * 1000)))
                    db.add(ActivityEvent(user_id=user.id, event_type="chatbot_interaction", target=request.symbol,
                                         status="success", duration_ms=round((perf_counter() - started) * 1000)))
                    db.commit()
                return {"answer": content, "source": "ai", "research_timestamp": research["created_at"] if research else None}
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            logger.warning("AI chatbot request failed (%s, HTTP %s)", type(exc).__name__, status or "n/a")
            provider_failed = True
    answer = _local_answer(request.message, request.symbol, research)
    if answer:
        if hasattr(db, "add"):
            db.add(ChatbotUsage(user_id=user.id, status="success", source="saved_research" if research else "built_in",
                                duration_ms=round((perf_counter() - started) * 1000)))
            db.add(ActivityEvent(user_id=user.id, event_type="chatbot_interaction",
                                 target=request.symbol, status="success",
                                 duration_ms=round((perf_counter() - started) * 1000)))
            db.commit()
        return {"answer": answer, "source": "saved_research" if research else "built_in_guidance",
                "research_timestamp": research["created_at"] if research else None}
    if provider_failed:
        if hasattr(db, "add"):
            db.add(ChatbotUsage(user_id=user.id, status="failed", source="ai_unavailable",
                                duration_ms=round((perf_counter() - started) * 1000),
                                error_message="AI provider request failed"))
            db.commit()
        return {"answer": "Groq is temporarily unavailable, so I could not answer that yet. You can try again, or ask me about the dashboard, a market concept, or a saved research report.", "source": "ai_unavailable", "retryable": True}
    if hasattr(db, "add"):
        db.add(ChatbotUsage(user_id=user.id, status="success", source="not_configured",
                            duration_ms=round((perf_counter() - started) * 1000)))
        db.commit()
    return {"answer": "Groq chat is not configured right now. Add GROQ_API_KEY to the backend environment, then I can answer general questions as well as help with site questions and saved research.", "source": "ai_unavailable", "retryable": False}
