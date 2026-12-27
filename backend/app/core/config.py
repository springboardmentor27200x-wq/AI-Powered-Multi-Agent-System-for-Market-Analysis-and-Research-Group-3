import os
from dotenv import load_dotenv

load_dotenv()

FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY")

FINNHUB_BASE_URL = "https://finnhub.io/api/v1"
