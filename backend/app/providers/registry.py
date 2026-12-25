"""Live provider selection. Recorded inputs are restricted to the offline test harness."""

from app.config import Settings
from app.providers.base import PriceProvider
from app.providers.recorded_provider import RecordedProvider
from app.providers.yfinance_provider import YFinanceProvider


def get_price_provider(settings: Settings) -> PriceProvider:
    if settings.environment == "test" and settings.provider_mode == "recorded":
        return RecordedProvider(settings.fixtures_dir)
    if settings.market_data_url:
        from app.providers.gateway import GatewayPrices

        return GatewayPrices(settings)
    return YFinanceProvider()
