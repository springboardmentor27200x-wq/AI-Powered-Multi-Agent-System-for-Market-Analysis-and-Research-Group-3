from fastapi import APIRouter
from backend.app.api.routes import (
    health,
    auth,
    demo,
    admin,
    stocks,
    market_data,
    documents,
    news,
    refresh,
    sources,
    search_history,
    watchlist,
    assistant,
    agents,
    workflows,
    market_intelligence,
)

api_router = APIRouter()

api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, tags=["Authentication"])
api_router.include_router(demo.router, tags=["Demo Requests"])
api_router.include_router(admin.router, tags=["Administration"])
api_router.include_router(market_intelligence.router)
api_router.include_router(stocks.router, prefix="/stocks", tags=["Stocks"])
api_router.include_router(market_data.router, prefix="/market-data", tags=["Market Data"])
api_router.include_router(documents.router, prefix="/documents", tags=["Financial Documents"])
api_router.include_router(news.router, prefix="/news", tags=["Financial News"])
api_router.include_router(refresh.router, prefix="/refresh", tags=["Data Refresh"])
api_router.include_router(sources.router, prefix="/sources", tags=["Data Sources"])
api_router.include_router(search_history.router, prefix="/search-history", tags=["Search History"])
api_router.include_router(watchlist.router, prefix="/watchlist", tags=["Watchlist"])
api_router.include_router(assistant.router, prefix="/assistant", tags=["Research Copilot"])
api_router.include_router(agents.router, tags=["Research Agents"])
api_router.include_router(workflows.router, tags=["Comprehensive Research Workflows"])
