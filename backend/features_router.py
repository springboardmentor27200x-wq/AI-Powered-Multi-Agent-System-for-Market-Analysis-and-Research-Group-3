# backend/features_router.py
from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime
import os
import yfinance as yf
from google import genai

router = APIRouter(prefix="/api", tags=["Enhanced Features"])


# In-memory stores (replace with SQLAlchemy models for PostgreSQL persistence)
CHAT_HISTORY: Dict[str, List[Dict[str, str]]] = {}
VIRTUAL_PORTFOLIO: List[Dict[str, Any]] = [
    {"ticker": "TCS", "exchange": "NSE", "qty": 100, "avg_price": 2310.0},
    {"ticker": "INFY", "exchange": "NSE", "qty": 150, "avg_price": 1480.0},
]
ALERTS: List[Dict[str, Any]] = [
    {"id": 1, "ticker": "TCS", "condition": "Price > 2550", "active": True},
    {"id": 2, "ticker": "TCS", "condition": "RSI < 30", "active": True},
]

# ---------- 1. AI Analyst Chatbot ----------
class ChatRequest(BaseModel):
    ticker: str
    message: str
    risk_profile: Optional[str] = "Moderate"
    report_context: Optional[Dict[str, Any]] = None

@router.post("/chat")
async def chat_with_analyst(req: ChatRequest):
    history = CHAT_HISTORY.setdefault(req.ticker, [])
    context_str = str(req.report_context or {})[:6000]

    prompt = f"""You are the AI Analyst inside a Multi-Agent Stock Research platform.
Active Stock: {req.ticker}
User Risk Profile: {req.risk_profile}
Verified Agent Context: {context_str}

Instructions:
1. For questions specifically about the active stock ({req.ticker})—such as its fundamentals, technical signals, news, risks, or investor verdict—use the Verified Agent Context above and cite the agent in square brackets (e.g., [Fundamental Agent], [Technical Agent], [News Agent], [Risk Agent]). If a specific metric for {req.ticker} is missing from the context, state that clearly.
2. For general stock market, financial ratio, or technical indicator definitions/concepts (e.g., "what is the stock market", "difference between SMA 20 and SMA 50", "what is P/E ratio"), answer clearly and concisely using your general financial knowledge.
3. Format your reply cleanly using short bullet points and **bold** key terms.

User Question: {req.message}
"""
    try:
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        response = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
        reply = response.text
    except Exception as exc:
        print(f"Chat failed: {exc}")
        reply = (
            f"Based on the available {req.ticker} analysis, "
            f"I recommend reviewing the Fundamental and Risk tabs for exact figures. "
            f"(Tip: Set GEMINI_API_KEY in .env for live AI answers.)"
        )

    history.append({"role": "user", "content": req.message, "time": datetime.utcnow().isoformat()})
    history.append({"role": "assistant", "content": reply, "time": datetime.utcnow().isoformat()})
    return {"reply": reply, "history": history[-10:]}

# ---------- 2. Side-by-Side Peer Comparison ----------
@router.get("/compare")
async def compare_stocks(primary: str, peer: str, exchange: str = "NSE"):
    suffix = ".NS" if exchange.upper() == "NSE" else (".BO" if exchange.upper() == "BSE" else "")
    def fetch_metrics(symbol: str):
        t = yf.Ticker(f"{symbol}{suffix}")
        info = t.info or {}
        return {
            "ticker": symbol.upper(),
            "price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "pe_ratio": round(info["trailingPE"], 2) if info.get("trailingPE") else "N/A",
            "roe": f"{round(info['returnOnEquity'] * 100, 2)}%" if info.get("returnOnEquity") else "N/A",
            "net_margin": f"{round(info['profitMargins'] * 100, 2)}%" if info.get("profitMargins") else "N/A",
            "debt_to_equity": info.get("debtToEquity", "N/A"),
        }
    return {"primary": fetch_metrics(primary), "peer": fetch_metrics(peer)}
# ---------- 3. PDF / Earnings Call Analyzer ----------
@router.post("/pdf/analyze")
async def analyze_earnings_pdf(ticker: str, file: UploadFile = File(...)):
    import json
    from io import BytesIO
    import os
    from pypdf import PdfReader

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    content = await file.read()
    size_kb = round(len(content) / 1024, 1)

    try:
        reader = PdfReader(BytesIO(content))
        text = "\n".join(page.extract_text() or "" for page in reader.pages[:10]).strip()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {str(e)}")

    if not text:
        return {
            "ticker": ticker.upper(),
            "filename": file.filename,
            "size_kb": size_kb,
            "highlights": ["No readable text found in this PDF (it may be scanned/image-only)."],
            "red_flags": ["Upload a text-based earnings report or PDF for AI extraction."],
        }

    api_key = os.getenv("GEMINI_API_KEY")
    if api_key:
        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            prompt = (
                f"Analyze this earnings report / PDF for {ticker.upper()}. "
                "Respond strictly in JSON with keys: "
                "\"highlights\" (list of 3-4 short bullet strings) and "
                "\"red_flags\" (list of 2-3 short bullet strings).\n\n"
                f"TEXT:\n{text[:6000]}"
            )
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
            )
            raw = resp.text.strip().strip("`")
            if raw.startswith("json"):
                raw = raw[4:].strip()
            parsed = json.loads(raw)
            return {
                "ticker": ticker.upper(),
                "filename": file.filename,
                "size_kb": size_kb,
                "highlights": parsed.get("highlights", []),
                "red_flags": parsed.get("red_flags", []),
            }
        except Exception:
            pass

    return {
        "ticker": ticker.upper(),
        "filename": file.filename,
        "size_kb": size_kb,
        "highlights": [
            f"Successfully parsed {len(reader.pages)} page(s) ({size_kb} KB).",
            "Preview: " + text[:180].replace("\n", " ") + "...",
        ],
        "red_flags": ["Set GEMINI_API_KEY on backend for full AI-powered red-flag detection."],
    }

# ---------- 4. Virtual Portfolio (Paper Trading) ----------
class TradeRequest(BaseModel):
    ticker: str
    exchange: str = "NSE"
    qty: int
    avg_price: float

@router.get("/portfolio")
async def get_portfolio():
    return {"holdings": VIRTUAL_PORTFOLIO}

@router.post("/portfolio/add")
async def add_holding(trade: TradeRequest):
    VIRTUAL_PORTFOLIO.append(trade.dict())
    return {"status": "added", "holdings": VIRTUAL_PORTFOLIO}

# ---------- 5. Price & Indicator Alerts ----------
class AlertRequest(BaseModel):
    ticker: str
    condition: str  # e.g., "Price > 2550" or "RSI < 30"

@router.get("/alerts")
async def list_alerts():
    return {"alerts": ALERTS}

@router.post("/alerts")
async def create_alert(req: AlertRequest):
    alert = {"id": len(ALERTS) + 1, "ticker": req.ticker.upper(), "condition": req.condition, "active": True}
    ALERTS.append(alert)
    return {"status": "created", "alert": alert}