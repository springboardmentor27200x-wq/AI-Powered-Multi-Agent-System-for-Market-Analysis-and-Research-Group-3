
from pydantic import BaseModel


class TechnicalAnalysisResponse(BaseModel):
    symbol: str
    latest_close: float | None
    sma_20: float | None
    sma_50: float | None
    ema_20: float | None
    rsi_14: float | None
    rsi_signal: str
    macd: float | None
    macd_signal: float | None
    macd_histogram: float | None
    trend: str
    data_points: int
