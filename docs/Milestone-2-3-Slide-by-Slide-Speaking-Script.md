# Milestones 2 and 3 — Slide-by-Slide Speaking Script

Use this as a separate presenter-notes file alongside the mentor presentation. The wording is designed to be spoken naturally; adjust the ticker and demo details to match what is currently available on your machine.

## Slide 1 — Title and objective

“My project is a stock research platform. Milestone 2 added individual analysis agents for different financial signals. Milestone 3 added a LangGraph workflow that coordinates those agents, creates a combined report, and saves the research task and its results.”

## Slide 2 — Milestone status

“Milestone 2 covers the individual analysis and dashboard results. Milestone 3 builds on those agents by coordinating them into a supervised workflow. I’ll show both the website experience and how a generated report is stored.”

## Slide 3 — System architecture

“The user selects a stock in the React website. The authenticated request goes to the FastAPI backend, which gets market and news inputs, runs the analysis agents, and returns results. For a supervised report, the research workflow also saves the task, agent results, report, and source documents to the configured database.”

## Slide 4 — Milestone 2: four agents

“Milestone 2 has four agents. Fundamental analysis reports ratios such as P/E, P/B, and ROE when the data is available. Technical analysis calculates SMA, EMA, RSI, and MACD. The news agent returns attributed articles and provider sentiment when supplied. The risk agent calculates annualized volatility, historical VaR, and maximum drawdown.”

## Slide 5 — Methods and data quality

“The calculations use defined methods and lookback periods. When there isn’t enough history or a provider doesn’t return an input, the system leaves the value unavailable and reports a limitation instead of inventing a number. Technical calculations can use warm-up price history, while displayed points are limited to the selected date range.”

## Slide 6 — Milestone 3: LangGraph workflow

“The research endpoint starts a LangGraph StateGraph. The graph prepares shared data, runs the four agent nodes, validates their combined output, fetches a price snapshot, builds the report, and persists the results. Conditional edges retry selected stages, with a bounded number of attempts. The workflow currently runs synchronously as part of the API request.”

## Slide 7 — Report and reviewability

“The report combines the agent outputs with their statuses, findings, limitations, and news sources. If RSI and MACD point in opposing directions, the report records that as a conflicting finding for review. It does not choose a winning signal or produce a buy or sell recommendation.”

## Slide 8 — PostgreSQL persistence

“A generated report is linked to a research task. PostgreSQL stores that task along with the agent results, report, and source documents. I can use the task ID to connect the website report to its database records, and the website can list and reopen saved research.”

## Slide 9 — Constraints and next steps

“There are some current limitations. The workflow runs synchronously, so slow provider responses can make report generation take longer. Provider data can be partial or unavailable. The database setup creates missing tables at startup and includes a targeted constraint adjustment; it is not a general versioned migration system. Background jobs and versioned migrations are possible next steps.”

## Slide 10 — Summary and questions

“Milestone 2 provides four typed analysis agents and displays their results. Milestone 3 coordinates those agents with LangGraph, builds a source-attributed report, and saves it for later retrieval. I can demonstrate the workflow in the website and inspect the stored records in PostgreSQL. I’m happy to discuss which next step would be most useful.”

## Live demo cues

1. Sign in and load a familiar ticker in the website.
2. Show the individual agent metrics, charts, news, and any displayed limitations.
3. Click **Generate report** and show the combined report and its saved entry.
4. Reopen the report from the saved reports list.
5. In the PostgreSQL extension, query `research_tasks`, `agent_results`, `research_reports`, and `source_documents` using the generated task ID.
6. If asked to show implementation, open `backend/app/analysis/supervisor.py` for the graph and `backend/app/routes/research.py` for the API endpoint that starts the workflow.

## Likely mentor questions

**What does LangGraph do here?**

“It runs and routes the research workflow through graph nodes and conditional retry paths. The financial calculations are deterministic functions; LangGraph coordinates them.”

**What happens if provider data is missing?**

“The agent reports a partial or unavailable status with limitations, and those details remain visible in the report.”

**How do you confirm the report was saved?**

“I show it in the saved reports list, then query PostgreSQL by its research task ID to inspect the linked agent results, report, and sources.”

**Does the system make investment recommendations?**

“No. It presents calculations and source-attributed findings for review; it does not produce a buy or sell recommendation.”
