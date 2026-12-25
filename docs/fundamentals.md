# Standalone fundamental analysis

After `make db` and `make seed`, run from `backend/`:

```sh
uv run python -m app.cli fundamentals AAPL --exchange NASDAQ
uv run python -m app.cli fundamentals RELIANCE --exchange NSE
```

For the licensed integration see [the adapter contract](feed-specialists.md).
Local US and Indian requests can use Yahoo Finance annual statement snapshots. To use SEC annual filings
for US requests, set `SEC_USER_AGENT` to the application name and your contact email.
Historical US requests require SEC access and omit current market capitalization.
Valuation for current requests uses the current quote when its currency matches the statements.

Each run analyzes the latest available fiscal year and uses the preceding year for
revenue growth and average-equity ROE. Growth, margin and ROE are fractions.
P/E uses annual net income. P/B uses fiscal year-end equity. Missing inputs and
nonpositive denominators appear in limitations. The CLI returns 2 for unavailable results.

The brief compares annual net income in the reporting currency. For TCS/INFY, V/MA, and
KO/PEP, it also compares net margins when annual statements end within 93
days of each other. The result includes each issuer’s source and fiscal year end.
Statements older than 18 months carry a warning.

Margins can be compared across reporting currencies. Valuation multiples require the
market capitalization and financial statements to use the same currency.
