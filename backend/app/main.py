from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.research import router as research_router
from app.api.stocks import router as stock_router
from app.api.fundamentals import router as fundamental_router
from app.api.technical import router as technical_router
from app.api.news import router as news_router
from app.api.risk import router as risk_router
from app.db.database import Base, engine
from app.models import models


Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Multi-Agent Stock Research Analyst",
    description="AI-powered stock research platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(research_router)
app.include_router(stock_router)
app.include_router(fundamental_router)
app.include_router(technical_router)
app.include_router(news_router)
app.include_router(risk_router)


@app.get("/")
def home():
    return {
        "message": "Multi-Agent Stock Research Analyst API is running"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}