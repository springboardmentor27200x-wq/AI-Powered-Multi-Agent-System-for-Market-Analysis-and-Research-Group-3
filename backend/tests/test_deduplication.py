import datetime
from backend.app.services.news_collector import NewsCollector


def test_content_hash_deterministic():
    pub_date = datetime.datetime(2024, 10, 15, 12, 0, 0, tzinfo=datetime.timezone.utc)
    hash1 = NewsCollector.generate_content_hash(
        title="Reliance Reports Strong Q2 Results",
        publisher="Economic Times",
        published_at=pub_date
    )
    hash2 = NewsCollector.generate_content_hash(
        title="reliance reports strong q2 results",
        publisher="Economic Times",
        published_at=pub_date
    )
    assert hash1 == hash2


def test_content_hash_different_on_diff_title():
    pub_date = datetime.datetime(2024, 10, 15, 12, 0, 0, tzinfo=datetime.timezone.utc)
    hash1 = NewsCollector.generate_content_hash("Title A", "Publisher", pub_date)
    hash2 = NewsCollector.generate_content_hash("Title B", "Publisher", pub_date)
    assert hash1 != hash2


def test_market_price_deduplication_in_db():
    from backend.app.db.session import SessionLocal
    from backend.app.db import models
    from backend.app.services.market_data_collector import MarketDataCollector, BaseMarketDataProvider
    import pandas as pd

    class MockProvider(BaseMarketDataProvider):
        def fetch_ohlcv(self, provider_symbol: str, period: str = "1y"):
            df = pd.DataFrame({
                "date": [datetime.date(2024, 1, 10), datetime.date(2024, 1, 11)],
                "open": [100.0, 102.0],
                "high": [105.0, 106.0],
                "low": [99.0, 101.0],
                "close": [104.0, 105.0],
                "adj_close": [104.0, 105.0],
                "volume": [5000, 6000]
            })
            return df, {
                "source": "mock_provider",
                "retrieved_at": datetime.datetime.now(datetime.timezone.utc)
            }

    db = SessionLocal()
    try:
        # Create or fetch test stock
        stock = db.query(models.Stock).filter(models.Stock.ticker == "TESTDEDUP").first()
        if not stock:
            stock = models.Stock(
                ticker="TESTDEDUP",
                name="Test Deduplication Corp",
                exchange="NSE",
                currency="INR",
                provider_symbol="TESTDEDUP.NS"
            )
            db.add(stock)
            db.commit()
            db.refresh(stock)

        collector = MarketDataCollector(provider=MockProvider())
        # First run: inserts 2 records
        res1 = collector.collect_and_store(db, stock)
        assert res1["records_ingested"] >= 0

        # Second run: must skip all existing dates
        res2 = collector.collect_and_store(db, stock)
        assert res2["records_ingested"] == 0
        assert res2["records_skipped"] == 2

    finally:
        # Clean up test stock
        if stock:
            db.delete(stock)
            db.commit()
        db.close()

