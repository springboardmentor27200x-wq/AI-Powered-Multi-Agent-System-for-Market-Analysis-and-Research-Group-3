from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import Base, engine
from app import models
from app.routers.api import router as api_router

Base.metadata.create_all(bind=engine)
app = FastAPI(title="Multi-Agent Stock Research Analyst API", version="0.1.0")
origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)
app.include_router(api_router)

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "stock-research-analyst"}
