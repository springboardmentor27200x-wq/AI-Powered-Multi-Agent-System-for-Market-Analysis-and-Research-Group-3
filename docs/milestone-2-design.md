# Milestone 2: Financial Analysis Tools and Individual Agents

## Delivered scope

**Milestone 2 implementation is complete.** The authenticated `GET /stock/analysis` endpoint runs four independent deterministic agents and returns typed outputs for fundamental, technical, news, and risk. Each agent reports a status (`completed`, `partial`, `unavailable`, or `failed`), typed data, and limitations. The dashboard displays the ratios, technical readings, risk measures, and attributed news. This milestone does not add supervisor orchestration or report generation; those remain Milestone 3 work.

The endpoint accepts the same symbol and date-range parameters as `/stock/research`, including today, yesterday, last 7 days, last month, last 3 months, and a rolling number of years. Single-trading-day ranges can return one price observation; daily change is marked unavailable when no comparison close is inside that selected range. Price history is validated using the Milestone 1 OHLCV validator. For BSE `.BO` symbols, the backend retries the corresponding NSE `.NS` ticker when BSE returns fewer than a conservative minimum number of observations for the requested date span, unless the user explicitly selected an exchange. Risk calculations use only the requested period. Technical calculations fetch up to 180 calendar days of warm-up history, compute indicators across the warm-up and requested prices, then return only points inside the requested range. This lets short ranges such as Last 7 days show SMA/EMA values when enough preceding observations exist. The NewsData.io integration supplies article links, publication dates, snippets, and provider sentiment when present. Provider failures return structured unavailable agent results.

## Calculations

| Output | Method |
|---|---|
| P/E | Current price divided by trailing EPS; falls back to Yahoo Finance `trailingPE` when raw inputs are missing |
| P/B | Current price divided by book value per share; falls back to Yahoo Finance `priceToBook` |
| ROE | Net income to common divided by total stockholders' equity; falls back to Yahoo Finance `returnOnEquity` |
| SMA / EMA | 20-observation simple moving average and unadjusted exponential moving average |
| RSI | Wilder-smoothed RSI(14), seeded with the first 14 close-to-close gains and losses (15 close observations) |
| MACD | EMA(12) minus EMA(26), with EMA(9) signal and histogram |
| Annualized volatility | Sample standard deviation of daily simple returns multiplied by sqrt(252) |
| Historical VaR | Nonnegative loss at the empirical 5th percentile of daily simple returns |
| Maximum drawdown | Minimum peak-to-trough decline in compounded close-to-close wealth |

Technical output includes dated indicator series clipped to the requested period and latest values. Values are null until enough observations exist for the corresponding lookback, including 20 observations for SMA/EMA and 34 for the MACD signal. Risk output includes the observation count and methodology. Fundamentals depend on provider-reported inputs and can be stale or unavailable; missing ratios remain null. News results retain each article's source, original link, publication date, and short provider snippet; sentiment is summarized only when NewsData.io provides sentiment observations.

## API response shape

```json
{
  "symbol": "RELIANCE.BO",
  "data_symbol": "RELIANCE.NS",
  "fundamental": {"agent_name": "fundamental", "status": "partial", "data": {}, "limitations": []},
  "technical": {"agent_name": "technical", "status": "completed", "data": {}, "limitations": []},
  "news": {"agent_name": "news", "status": "completed", "data": {}, "limitations": []},
  "risk": {"agent_name": "risk", "status": "completed", "data": {}, "limitations": []}
}
```

The dashboard shows ratios, latest RSI and MACD, annualized volatility, historical VaR, and maximum drawdown. SMA and EMA are overlaid on the close chart. News remains a separate panel with source attribution and links. Agent data has specific Pydantic models in `backend/app/analysis/schemas.py`, so malformed result shapes fail response validation rather than silently passing as arbitrary dictionaries.

## Calculation validation

Calculation functions are isolated in `backend/app/analysis/calculations.py`. `backend/tests/test_milestone2.py` validates financial ratios against direct arithmetic, SMA/EMA/MACD against independent recurrence calculations, RSI against an independently seeded Wilder calculation, and volatility/VaR/drawdown against independent return statistics. It also checks short-range warm-up clipping, typed output validation, and structured handling of Yahoo Finance and NewsData.io failures. Live provider contract tests are not part of the deterministic suite; provider availability and freshness remain external limitations.
