# Milestone 3: Supervisor Agent and Report Generation

## Database decision
The brief lists PostgreSQL. **This project deliberately stays on MongoDB.** The collections map one to one onto the
tables in the brief: `users`, `research_tasks`, `agent_results`, `source_documents`, `research_reports`, `saved_stocks`.
All Milestone 3 persistence goes through `backend/app/services/store.py` (workflow progress and reports) and
`services/analysis.py` (agent results and sources), so the database stays a contained concern.

## Run it
```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt     # adds langgraph (and the optional anthropic SDK)
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m scripts.live_research RELIANCE NSE   # whole workflow on live data, no server needed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Frontend: `cd frontend; npm run dev`. In the app: pick a stock, optionally type a **Research focus** (for example
"how risky is it?" or "news only"), press **Run research**, then read the **Research report** page.

`ANTHROPIC_API_KEY` is optional. Without it the whole workflow works: the plan comes from keyword rules and the report
summary from a template. With it, the planner and the executive summary use the LLM, behind the safety checks below.

## How the workflow runs
```
START -> make_plan -> select_next --run--> run_agent -> check_output --retry--> run_agent
                          |                                  |
                          |                                  +--next--> select_next
                          +--finish--> find_conflicts -> write_report -> finish -> END
```
| Brief requirement | Where |
|---|---|
| Understand the request, plan the steps | `supervisor/planner.py`: LLM if configured, else keyword rules, else the full plan; always validated, risk always last |
| Assign tasks to specialised agents, track progress | `supervisor/supervisor.py` nodes; progress document saved after every step |
| State management and conditional transitions | `supervisor/state.py`; `route_after_select`, `route_after_check` |
| Validate structured outputs | `supervisor/validation.py` (status, metrics finite and present, sources carry link and dates) |
| Handle failures, bounded retries | `retryable` flag on agent outputs; at most `1 + SUPERVISOR_MAX_RETRIES` attempts, with backoff; permanent failures (unknown ticker, no news key) are never retried |
| Identify conflicting findings | `analysis/conflicts.py`, shared with the risk agent |
| Never invent data | failed agents stay `unavailable` and appear as gaps in the report |
| Report Generation Agent | `supervisor/report.py`: structured report plus Markdown; facts, calculated metrics and interpretation are tagged |
| Sources, timestamps, limitations | every source has a link, publication date (news) and retrieval time; limitations come from every agent plus validation notes |
| Persistence | task status and workflow progress on `research_tasks`; one stored result per agent; one report per task in `research_reports` |

### Safety checks on LLM text
The LLM never calculates anything. It receives only the report's formatted facts (never article text) and may only
write the planner's JSON and the executive summary. The summary is rejected, and the template used, if it contains a
number that is not in the facts, or investment-advice wording (`supervisor/guard.py`). The report records when and why
an AI summary was not used.

## API
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/tasks/{id}/research` | Start the supervised workflow in the background (202). Body: `{question?, peers?}` |
| GET | `/api/tasks/{id}/progress` | Plan, per-agent state and attempts, supervisor event log, timings, LLM usage |
| GET | `/api/tasks/{id}/report` | The consolidated report; `?format=markdown` downloads it |
| GET | `/api/research/capabilities` | Whether an LLM is configured, and the retry limit |

The Milestone 2 per-agent endpoints still work.

## Evaluation checklist (Week 6 criteria)
| Criterion | Evidence (tests in `backend/tests/test_supervisor.py` unless noted) |
|---|---|
| Supervisor routes tasks to the appropriate agents | `test_keywords_choose_the_agents_and_risk_always_runs_last`, `test_llm_plan_is_used_when_valid_and_sanitised`, `test_sanitize_and_keyword_plans` |
| Agent failures are handled correctly | `test_transient_failure_is_retried_until_it_succeeds`, `test_retries_are_bounded_and_the_workflow_still_finishes`, `test_permanent_failures_are_not_retried`, `test_news_outage_is_retried_by_the_supervisor_and_invents_nothing`, `test_an_agent_that_raises_is_contained`, `test_invalid_output_is_retried_then_downgraded_to_partial` |
| Results are consolidated into a report | `test_full_workflow_runs_all_agents_and_stores_the_report`, `test_report_has_every_required_part_with_sources_and_limitations`, `test_markdown_report_contains_all_sections_and_tags` |
| Reports include source metadata and limitations | same tests: every source has `retrieved_at`, news has link and date, limitations are non-empty |
| Tasks and outputs are persisted | `test_full_workflow...` (task status, workflow, 4 results, 1 report), `test_rerunning_replaces_the_report_and_results`, `test_progress_is_published_while_agents_run` |
| Conflicting findings identified | `test_conflicts_between_analyses_are_detected_as_structured_records` |
| End-to-end through the API | `tests/test_research_api.py` (needs FastAPI; run it on your machine) |

## Known limits
- Reports are one page of structured data. PDF is produced with the browser's print dialog, not on the server.
- Sentiment is still a word-list classifier, and the LLM planner and summary have not been run against a live model
  in the development sandbox (they are tested with a scripted fake).
- If the server restarts during a run, the task keeps a stale `running` state; a new run is allowed after 15 minutes.
- Cost and response-time dashboards (Milestone 4) can build on the stored timings and token counts.
