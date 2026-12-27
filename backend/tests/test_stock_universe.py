
from app.core.stock_universe import INITIAL_STOCKS
from app.services.stock_service import get_stock_history

print("\nSTOCK DATA VALIDATION")
print("-" * 50)

passed = 0
failed = 0

for stock in INITIAL_STOCKS:
    ticker = stock["ticker"]

    try:
        data = get_stock_history(ticker, "1y")

        if data.empty:
            raise ValueError("No data returned")

        print(f"PASS: {ticker} - {len(data)} records")
        passed += 1

    except Exception as error:
        print(f"FAIL: {ticker} - {error}")
        failed += 1

print("-" * 50)
print(f"Total stocks: {len(INITIAL_STOCKS)}")
print(f"Successful: {passed}")
print(f"Failed: {failed}")
