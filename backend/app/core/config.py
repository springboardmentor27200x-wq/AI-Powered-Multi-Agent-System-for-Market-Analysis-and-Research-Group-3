import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "change-me-in-production-32-char-minimum")
NEWSDATA_API_KEY = os.getenv("NEWSDATA_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
AI_CHAT_API_KEY = GROQ_API_KEY or os.getenv("AI_CHAT_API_KEY", "")
AI_CHAT_BASE_URL = os.getenv("AI_CHAT_BASE_URL", "https://api.groq.com/openai/v1")
AI_CHAT_MODEL = os.getenv("AI_CHAT_MODEL", "openai/gpt-oss-20b")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24
