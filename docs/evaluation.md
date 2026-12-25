# Milestone 4 evaluation

Run the offline benchmark from the repository root after `make setup`.

```sh
cd backend
uv run python -m app.evaluate
uv run pytest tests/test_evaluation.py
```

[The benchmark](../backend/app/evaluate.py) migrates a temporary SQLite database,
seeds the catalog, creates an account and searches for each ticker. It submits four
one-year research requests through FastAPI, polls the running LangGraph worker and
reads each persisted report through the authenticated reports API. It forces
recorded inputs and deterministic narration even when a Gemini key is configured.
The command prints JSON and exits with a nonzero status on a failed check.

## Results on December 17, 2026

All four requests completed. The mean time to retrieve a saved report was **34.4 ms**
and the median was **31.9 ms**. Each row represents one run on the development machine.

| Ticker | Elapsed | Sections with evidence | Evidence linked to sources | Verified facts | Calculations matching references |
| --- | ---: | ---: | ---: | ---: | ---: |
| AAPL | 43.5 ms | 4/4 | 16/16 | 2/2 | 14/14 |
| RELIANCE | 33.5 ms | 4/4 | 18/18 | 2/2 | 14/14 |
| MSFT | 30.1 ms | 2/4 | 6/6 | None expected | 8/8 |
| TCS | 30.4 ms | 2/4 | 6/6 | None expected | 8/8 |
| **Total** | | **12/16** | **46/46** | **4/4** | **44/44** |

**Completion and recovery.** All 16 specialist executions reached a completed
state. Twelve returned usable evidence. The other four disclosed missing financial
statements and headlines for MSFT and TCS. The benchmark requires an explicit reason
for each missing section and checks that it contains no invented findings. It also
checks the report identity, requested period, specialist statuses and the presence
of conflicting signals for RELIANCE. A simulated timeout on the first AAPL news
attempt triggered a retry. The second attempt returned the expected news evidence.

**Calculation accuracy.** All 44 selected values matched independent references
within an absolute tolerance of 1e-8 or relative tolerance of 1e-9. For each listing
the benchmark reads the adjusted closes directly from the CSV and uses pandas to
compute the last SMA, EMA, Wilder RSI, MACD, signal, histogram, annualized sample
volatility and maximum drawdown. For AAPL and RELIANCE it also computes revenue
growth, net margin, debt to equity, return on average equity, price to annual
earnings and price to book from the synthetic annual statements. These checks
compare the saved numerical values before display rounding.

**Citation coverage.** Every evidence row had a valid reference to a source record
with a URL and retrieval timestamp. Every interpretation linked to evidence with
resolvable sources. Coverage alone cannot establish that a cited document supports
a claim.

**Citation correctness.** All four evidence rows classified as facts matched the
[recorded inputs](../backend/app/data/fixtures/). For each news summary the
benchmark verifies the excerpt, link and publication timestamp against the RSS
item. For each net income comparison it reconstructs both amounts, currency and
fiscal dates from the fixture files and checks the issuer-specific source URL.
The two price-only reports contained no factual claims of these types. The
[negative test](../backend/tests/test_evaluation.py) changes a citation to a valid
but unrelated source, changes a claim and breaks references to verify that the
audit detects each error. This comparison covers the synthetic data only. It does
not establish the accuracy of model prose or verify live publisher pages.

## Per-task measurements

`GET /api/research/{task_id}` returns `elapsed_ms` from submission to the worker's
terminal state, including queue time. The benchmark also times the client request,
polling and retrieval. The two measurements have different endpoints.

The report step saves token counts from each model response, including responses
rejected for invalid citations. Set `REPORT_INPUT_USD_PER_MILLION` and
`REPORT_OUTPUT_USD_PER_MILLION` to the model's applicable rates. The API estimates
the cost from prompt tokens and output tokens, including thinking tokens.
[Gemini response metadata](https://aistudio.google.com/api-reference/generate-content)
defines the token fields used for this estimate.

Missing rates leave `model_usage.estimated_cost_usd` null. Missing usage for any
attempt leaves `model_usage` null. Rule-based summaries use zero model tokens.
Estimates assume uniform rates and exclude discounts, free allowances,
infrastructure and data-provider fees. Reconcile them with the provider invoice.

## Measurement limits and next steps

- Time runs from submitting the research request through receiving the saved
  report. It includes worker scheduling and polling at 10 ms intervals. Setup,
  sign-in, search, browser rendering and reference calculations are excluded.
  Four sequential requests give a local baseline. Measure concurrent traffic
  and tail latency separately on the intended deployment.
- External API cost was **$0 per task**. No paid model or data calls were made.
  The benchmark blocks Python socket connections and fails if attempted. This
  excludes machine and hosting costs. Live Gemini billing remains unverified.
- The recorded annual statements and news are synthetic and their example URLs
  identify fixtures. For live releases, sample primary documents and have a
  reviewer check interpretation support, context and freshness. Extend the
  reference set when adding fixture issuers or new factual claim types.
