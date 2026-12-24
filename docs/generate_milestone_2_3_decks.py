from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parent
OUT_MENTOR = ROOT / "Milestone-2-3-Mentor-Status.pptx"
OUT_GUIDE = ROOT / "Milestone-2-3-Presenter-Private-Guide.pptx"
W, H = 13.333, 7.5

NAVY = "071B2D"
NAVY2 = "0C2942"
PANEL = "12344E"
PANEL2 = "173D58"
WHITE = "F4F8FB"
MUTED = "A9BDCC"
CYAN = "42D6C5"
BLUE = "5FA8FF"
GOLD = "FFCA69"
GREEN = "7CE0A3"
RED = "FF8C8C"


def color(value):
    return RGBColor.from_string(value)


def textbox(slide, x, y, w, h, text, size=18, fg=WHITE, bold=False,
            font="Aptos", align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP,
            margin=0.03, italic=False):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = Inches(margin)
    tf.margin_right = Inches(margin)
    tf.margin_top = Inches(margin)
    tf.margin_bottom = Inches(margin)
    tf.vertical_anchor = valign
    p = tf.paragraphs[0]
    p.alignment = align
    p.space_after = Pt(0)
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color(fg)
    return box


def rect(slide, x, y, w, h, fill, radius=True, line=None):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color(fill)
    shape.line.fill.background() if line is None else None
    if line:
        shape.line.color.rgb = color(line)
    if radius:
        shape.adjustments[0] = 0.08
    return shape


def base_slide(prs, section, title, subtitle, number, private=False):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color(NAVY)
    rect(slide, 0, 0, W, 0.12, CYAN if not private else GOLD, False)
    textbox(slide, 0.62, 0.34, 7.0, 0.25, section.upper(), 10, CYAN if not private else GOLD, True)
    textbox(slide, 0.62, 0.7, 12.0, 0.55, title, 27, WHITE, True)
    if subtitle:
        textbox(slide, 0.65, 1.31, 12.0, 0.38, subtitle, 12, MUTED)
    rect(slide, 0.62, 7.08, 12.08, 0.015, PANEL2, False)
    footer = "EQUISENSE AI  •  INTERNAL PRESENTATION MATERIAL"
    if private:
        footer = "PRIVATE PRESENTER GUIDE  •  FOR YOUR PREPARATION ONLY"
    textbox(slide, 0.65, 7.15, 10.8, 0.18, footer, 8, MUTED)
    textbox(slide, 11.8, 7.12, 0.8, 0.22, f"{number:02d}", 9, MUTED, True, align=PP_ALIGN.RIGHT)
    return slide


def card(slide, x, y, w, h, heading, body, accent=CYAN, body_size=14):
    rect(slide, x, y, w, h, PANEL)
    rect(slide, x, y, 0.07, h, accent, False)
    textbox(slide, x + 0.22, y + 0.17, w - 0.42, 0.35, heading, 16, WHITE, True)
    textbox(slide, x + 0.22, y + 0.63, w - 0.42, h - 0.78, body, body_size, MUTED)


def pill(slide, x, y, w, label, fill, fg=NAVY):
    rect(slide, x, y, w, 0.35, fill)
    textbox(slide, x + 0.03, y + 0.02, w - 0.06, 0.28, label, 10, fg, True,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)


def mentor_deck():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)

    # 1 — cover
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid(); s.background.fill.fore_color.rgb = color(NAVY)
    rect(s, 0, 0, 0.17, H, CYAN, False)
    textbox(s, 0.95, 0.75, 7.4, 0.28, "EQUISENSE AI  /  PROJECT STATUS", 11, CYAN, True)
    textbox(s, 0.95, 1.5, 10.6, 1.25, "From market data to\nsaved research reports", 34, WHITE, True)
    textbox(s, 1.0, 3.15, 9.7, 0.55, "Milestones 2 + 3  •  Mentor review  •  11 December 2026", 17, MUTED)
    pill(s, 1.0, 4.2, 2.2, "MILESTONE 2  COMPLETE", CYAN)
    pill(s, 3.35, 4.2, 2.2, "MILESTONE 3  COMPLETE", GREEN)
    rect(s, 1.0, 5.15, 10.9, 1.15, NAVY2)
    textbox(s, 1.28, 5.37, 10.3, 0.7,
            "Four deterministic analysis agents, a supervised LangGraph workflow, validated report persistence, and a working live connection to both data providers.",
            16, WHITE)
    textbox(s, 1.0, 7.12, 10, 0.18, "EQUISENSE AI  •  MENTOR STATUS DECK", 8, MUTED)
    textbox(s, 11.8, 7.12, 0.8, 0.22, "01", 9, MUTED, True, align=PP_ALIGN.RIGHT)

    # 2 — executive status
    s = base_slide(prs, "Executive status", "Both milestones are implemented", "Status is based on the repository, backend suite, and live provider checks completed 11 Dec 2026.", 2)
    card(s, 0.65, 2.05, 5.85, 3.6, "MILESTONE 2  /  ANALYSIS", "Four agents: fundamental, technical, news, and risk.\n\nTyped API output with per-agent status and limitations.\n\nDashboard metrics and charts integrated.\n\nIndependent deterministic calculation tests.", CYAN, 15)
    card(s, 6.78, 2.05, 5.85, 3.6, "MILESTONE 3  /  ORCHESTRATION", "LangGraph coordinates preparation, agents, validation, snapshot, report, and persistence.\n\nAuthenticated create, list, and reopen report routes.\n\nFailures are recorded; unexpected node exceptions now mark tasks failed.", GREEN, 15)
    rect(s, 0.65, 5.93, 11.98, 0.73, NAVY2)
    textbox(s, 0.9, 6.12, 11.4, 0.3, "VERIFICATION  •  22 backend tests passed  •  Yahoo Finance + NewsData.io live requests succeeded", 14, WHITE, True, align=PP_ALIGN.CENTER)

    # 3 — system architecture
    s = base_slide(prs, "System architecture", "A clear path from user request to saved report", "Authentication and typed contracts connect the dashboard, provider data, analysis, workflow, and database.", 3)
    items = [
        (0.7, "React dashboard", "Ticker + date range\nJWT bearer token", BLUE),
        (3.15, "FastAPI", "Auth, validation,\nanalysis + research APIs", CYAN),
        (5.6, "Provider inputs", "Yahoo OHLCV + fundamentals\nNewsData.io articles", GOLD),
        (8.05, "Agent pipeline", "Four deterministic agents\nPydantic validation", GREEN),
        (10.5, "Saved output", "Report + sources + results\nSQLAlchemy database", BLUE),
    ]
    for x, head, body, accent in items:
        rect(s, x, 2.7, 2.05, 1.55, PANEL)
        rect(s, x, 2.7, 2.05, 0.08, accent, False)
        textbox(s, x + 0.12, 2.98, 1.8, 0.36, head, 14, WHITE, True, align=PP_ALIGN.CENTER)
        textbox(s, x + 0.12, 3.45, 1.8, 0.58, body, 11, MUTED, align=PP_ALIGN.CENTER)
    for x in (2.78, 5.23, 7.68, 10.13):
        textbox(s, x, 3.22, 0.3, 0.35, "→", 20, CYAN, True, align=PP_ALIGN.CENTER)
    rect(s, 1.15, 4.85, 11.0, 1.12, NAVY2)
    textbox(s, 1.42, 5.08, 10.5, 0.66,
            "POST /stock/analysis serves individual agent results.  POST /research/tasks runs the supervised workflow and persists an auditable report. Saved tasks are scoped to the authenticated user.",
            15, WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

    # 4 — agents
    s = base_slide(prs, "Milestone 2", "Four focused agents produce explainable outputs", "The calculations are deterministic: the same valid inputs produce the same analysis values.", 4)
    card(s, 0.65, 2.05, 5.85, 1.72, "01  FUNDAMENTAL", "P/E, P/B, and ROE. Calculates from raw fields where available; falls back to provider ratios.", CYAN, 13)
    card(s, 6.78, 2.05, 5.85, 1.72, "02  TECHNICAL", "SMA/EMA (20), Wilder RSI (14), and MACD (12/26/9). Warm-up history supports short display ranges.", BLUE, 13)
    card(s, 0.65, 4.0, 5.85, 1.72, "03  NEWS", "Recent linked articles with source, publication date, snippet, and provider sentiment when available.", GOLD, 13)
    card(s, 6.78, 4.0, 5.85, 1.72, "04  RISK", "Annualized volatility, empirical daily 95% historical VaR, and maximum drawdown for the selected range.", GREEN, 13)
    textbox(s, 0.9, 6.15, 11.5, 0.45, "Every agent returns a typed payload, a status, and limitations so missing inputs remain visible.", 15, WHITE, True, align=PP_ALIGN.CENTER)

    # 5 — calculations and data quality
    s = base_slide(prs, "Milestone 2", "Methods and missing-data behavior are explicit", "Indicators are calculated over warm-up history, then clipped to the user-selected range.", 5)
    card(s, 0.65, 2.05, 3.8, 3.75, "LOOK-BACKS", "SMA / EMA: 20 closes\nRSI: 15 close observations\nMACD signal: 34 closes\nRisk: daily close-to-close returns", CYAN, 15)
    card(s, 4.75, 2.05, 3.8, 3.75, "VALIDATION", "OHLCV checks include dates, duplicate days, finite numeric values, OHLC consistency, and nonnegative volume.\n\nData-quality counts surface excluded rows and missing fields.", BLUE, 14)
    card(s, 8.85, 2.05, 3.8, 3.75, "TRANSPARENCY", "Insufficient history yields nulls rather than invented numbers.\n\nProvider fallbacks are identified. Partial or unavailable agent results retain their limitations.", GOLD, 14)
    textbox(s, 0.9, 6.18, 11.5, 0.4, "This is decision-support research, not an automated buy/sell system or investment advice.", 14, MUTED, italic=True, align=PP_ALIGN.CENTER)

    # 6 — workflow
    s = base_slide(prs, "Milestone 3", "LangGraph supervises the report lifecycle", "The workflow is bounded, typed, and synchronous within the create-task request.", 6)
    steps = ["Create task", "Prepare\nprovider data", "Run four\nagents", "Validate\ncombined output", "Price\nsnapshot", "Build report", "Persist\nresults"]
    start_x, gap, width = 0.62, 0.18, 1.58
    for i, label in enumerate(steps):
        x = start_x + i * (width + gap)
        rect(s, x, 2.7, width, 1.0, PANEL)
        textbox(s, x + 0.06, 2.94, width - 0.12, 0.5, label, 12, WHITE, True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        if i < len(steps)-1:
            textbox(s, x + width, 3.03, gap, 0.3, "›", 19, CYAN, True, align=PP_ALIGN.CENTER)
    card(s, 0.75, 4.35, 5.7, 1.55, "BOUNDED RECOVERY", "Preparation and price snapshot retry up to three attempts. Unexpected graph exceptions also persist the task as failed.", GOLD, 13)
    card(s, 6.85, 4.35, 5.7, 1.55, "REVIEWER CONTEXT", "Opposing RSI/MACD signals are flagged as conflicting findings. The workflow does not resolve them into a trade recommendation.", GREEN, 13)

    # 7 — report and persistence
    s = base_slide(prs, "Milestone 3", "Research reports are saved and user-scoped", "A completed task stores the workflow output as linked records and returns it to the dashboard.", 7)
    card(s, 0.65, 2.1, 3.8, 3.85, "REPORT", "Executive summary\nPrice snapshot\nAgent findings + statuses\nConflicting findings\nNews citations\nLimitations + methods", CYAN, 14)
    card(s, 4.75, 2.1, 3.8, 3.85, "PERSISTENCE", "Research task lifecycle\nFour agent result records\nSource documents (URL dedupe)\nOne structured report per task\nSQLite fallback / PostgreSQL support", BLUE, 14)
    card(s, 8.85, 2.1, 3.8, 3.85, "USER FLOW", "Generate report\nList saved tasks\nReopen a report\nRead full saved outputs\nOther users cannot retrieve the task", GREEN, 14)
    textbox(s, 0.9, 6.25, 11.5, 0.35, "The dashboard keeps report generation and saved-report browsing in the research experience.", 14, MUTED, align=PP_ALIGN.CENTER)

    # 8 — validation and live checks
    s = base_slide(prs, "Verification", "Tests and live provider checks both succeeded", "Deterministic tests cover behavior; live checks confirm current connectivity only.", 8)
    card(s, 0.65, 2.05, 5.85, 3.72, "AUTOMATED SUITE  /  22 PASSED", "Milestones 1–3 backend tests.\n\nCalculation checks use independent reference arithmetic.\n\nWorkflow tests cover persistence, retry/failure paths, deduplication, conflict flags, and user access isolation.", CYAN, 14)
    card(s, 6.78, 2.05, 5.85, 3.72, "LIVE PROVIDERS  /  11 DEC 2026", "Yahoo Finance: 5 AAPL history rows; latest date Dec 10, close $341.43.\n\nNewsData.io: configured key accepted; 10 articles returned, sample source Benzinga.\n\nExternal availability and freshness can change.", GREEN, 14)
    textbox(s, 0.9, 6.18, 11.5, 0.42, "Provider calls were made outside the network sandbox after sandbox DNS requests failed.", 12, MUTED, italic=True, align=PP_ALIGN.CENTER)

    # 9 — constraints and current status
    s = base_slide(prs, "Honest boundaries", "Current implementation status and operating limits", "Completed milestones do not imply production-scale deployment readiness.", 9)
    card(s, 0.65, 2.05, 5.85, 3.8, "CURRENTLY IMPLEMENTED", "Milestone 2 deterministic analysis + dashboard.\n\nMilestone 3 supervised report flow + persistence.\n\nSQLAlchemy dependency is declared; all backend tests pass.\n\nLive Yahoo + NewsData requests succeeded.", GREEN, 14)
    card(s, 6.78, 2.05, 5.85, 3.8, "KNOWN OPERATING LIMITS", "Workflow runs synchronously; slow providers can extend request time.\n\nStartup uses create_all, not general schema migrations.\n\nMarket/news data can be delayed, incomplete, or unavailable.\n\nA single live request is not an uptime guarantee.", GOLD, 14)
    textbox(s, 0.9, 6.24, 11.5, 0.35, "Keep credentials server-side and do not present the dashboard as investment advice.", 14, MUTED, align=PP_ALIGN.CENTER)

    # 10 — close
    s = base_slide(prs, "Wrap-up", "Milestones 2 + 3 move the project from metrics to research workflow", "A validated foundation is in place for the next iteration.", 10)
    rect(s, 0.8, 2.18, 11.75, 2.0, NAVY2)
    textbox(s, 1.1, 2.53, 11.1, 1.2,
            "Market data  →  Explainable analysis  →  Supervised synthesis  →  Saved, reviewable report",
            24, WHITE, True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    card(s, 0.9, 4.75, 5.45, 1.25, "ACCOMPLISHMENT", "22 backend tests pass; both provider integrations responded live.", CYAN, 13)
    card(s, 6.95, 4.75, 5.45, 1.25, "MENTOR DISCUSSION", "Feedback requested on next priority: async workflow, migrations, or richer report review.", GOLD, 13)
    prs.save(OUT_MENTOR)


def guide_deck():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)

    # private cover
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid(); s.background.fill.fore_color.rgb = color(NAVY)
    rect(s, 0, 0, 0.17, H, GOLD, False)
    textbox(s, 0.95, 0.75, 8.5, 0.28, "PRIVATE PRESENTER GUIDE  /  NOT FOR MENTOR DISTRIBUTION", 10, GOLD, True)
    textbox(s, 0.95, 1.48, 10.8, 1.22, "Milestones 2 + 3\nPresenter preparation", 34, WHITE, True)
    textbox(s, 1.0, 3.15, 10.5, 0.58, "Technical explanations • speaking notes • demo plan • likely questions", 17, MUTED)
    rect(s, 1.0, 4.3, 10.9, 1.4, NAVY2)
    textbox(s, 1.28, 4.58, 10.3, 0.86,
            "Use this companion to understand the implementation and explain tradeoffs in your own words. Keep it separate from the mentor-facing deck.",
            16, WHITE, valign=MSO_ANCHOR.MIDDLE)
    textbox(s, 1.0, 7.12, 10, 0.18, "PRIVATE PRESENTER GUIDE  •  11 DECEMBER 2026", 8, MUTED)
    textbox(s, 11.8, 7.12, 0.8, 0.22, "01", 9, MUTED, True, align=PP_ALIGN.RIGHT)

    # 2 — opening narrative
    s = base_slide(prs, "Your narrative", "A 30-second opening", "Start with the problem solved and give the mentor a roadmap.", 2, True)
    card(s, 0.7, 2.05, 7.2, 3.8, "SAY IT IN YOUR OWN WORDS", "“Milestone 2 added four deterministic analysis modules for valuation, price momentum, news, and risk. Milestone 3 connects those outputs through a LangGraph workflow, creates a source-aware research report, and saves it so a user can reopen it. The backend suite has 22 passing tests, and I also checked live Yahoo Finance and NewsData.io connectivity.”", GOLD, 17)
    card(s, 8.2, 2.05, 4.4, 3.8, "THEN SET EXPECTATIONS", "This is explainable research support, not a buy/sell engine.\n\nThe workflow is synchronous.\n\nProvider results can be incomplete or delayed.\n\nInvite feedback on what to prioritize next.", CYAN, 15)

    # 3 — milestone 2 details
    s = base_slide(prs, "Technical prep", "Milestone 2: how the four agents work", "Keep the explanation concrete; each agent has its own data, status, and limitations.", 3, True)
    card(s, 0.65, 2.0, 5.85, 1.65, "FUNDAMENTAL", "P/E = price / trailing EPS; P/B = price / book value per share; ROE = net income / equity. Provider ratios are fallbacks when raw inputs are missing.", GOLD, 12)
    card(s, 6.78, 2.0, 5.85, 1.65, "TECHNICAL", "SMA / EMA 20, Wilder RSI 14, MACD 12/26/9. EMA uses recursive smoothing; RSI needs 15 closes; MACD signal needs 34 closes.", BLUE, 12)
    card(s, 0.65, 3.88, 5.85, 1.65, "NEWS", "NewsData.io articles retain links, source, publication date, and short snippet. Sentiment is summarized only when provider sentiment exists.", CYAN, 12)
    card(s, 6.78, 3.88, 5.85, 1.65, "RISK", "Annualized volatility uses sample standard deviation of daily simple returns × √252. Historical VaR uses the empirical 5th percentile; drawdown compounds close returns.", GREEN, 12)
    textbox(s, 0.9, 5.9, 11.5, 0.5, "If asked why deterministic: repeatability makes calculations testable and easier to explain; orchestration is LangGraph, while the metric math is not an LLM guess.", 13, WHITE, True, align=PP_ALIGN.CENTER)

    # 4 — edge cases
    s = base_slide(prs, "Technical prep", "Milestone 2: edge cases worth explaining", "These details show how the app avoids making the data look more certain than it is.", 4, True)
    card(s, 0.65, 2.05, 3.8, 3.75, "SHORT RANGE", "Technical indicators fetch up to 180 calendar days of warm-up data, calculate over the expanded series, then display only selected-range points.\n\nRisk metrics use only the selected period.", GOLD, 14)
    card(s, 4.75, 2.05, 3.8, 3.75, "MISSING INPUTS", "Insufficient lookback values stay null. Provider failures become unavailable agent results. Partial status and limitations remain in the response and report.", BLUE, 14)
    card(s, 8.85, 2.05, 3.8, 3.75, "EXCHANGE DATA", "If a BSE history is too short, matching NSE history may be used unless exchange is forced. The data symbol is returned so the substitution is visible.", CYAN, 14)
    textbox(s, 0.9, 6.15, 11.5, 0.4, "Do not call provider-reported fundamentals audited or guaranteed current.", 14, GOLD, True, align=PP_ALIGN.CENTER)

    # 5 — milestone 3 workflow
    s = base_slide(prs, "Technical prep", "Milestone 3: workflow and recovery", "Explain that the graph coordinates existing agents; it does not replace their calculations.", 5, True)
    card(s, 0.7, 2.05, 5.7, 3.8, "FLOW", "1. Create and commit a running task.\n2. Prepare price, fundamentals, and news inputs.\n3. Run fundamental → technical → news → risk nodes.\n4. Validate the combined typed output.\n5. Fetch a price snapshot and build the report.\n6. Persist agent results, sources, report, and final task status.", GOLD, 14)
    card(s, 6.85, 2.05, 5.7, 3.8, "RECOVERY", "Preparation and price snapshot retry up to three times.\n\nIf recovery fails, the task is marked failed and the request returns an error.\n\nAn unexpected node exception now also marks the already-created task failed.\n\nThis failure case has a regression test.", GREEN, 14)
    textbox(s, 0.9, 6.15, 11.5, 0.42, "If asked about asynchronous execution: it is not implemented; the current endpoint runs synchronously in the HTTP request.", 13, GOLD, True, align=PP_ALIGN.CENTER)

    # 6 — report explain
    s = base_slide(prs, "Technical prep", "What is saved and how conflicts are treated", "A report preserves what the agents found and where it came from.", 6, True)
    card(s, 0.7, 2.05, 5.7, 3.85, "SAVED OBJECTS", "ResearchTask: user, symbol, date range, workflow status.\n\nAgentResult: typed output + status for each agent.\n\nSourceDocument: URL, publisher, date, snippet, sentiment metadata; duplicate URLs are skipped.\n\nResearchReport: summary + structured report JSON.", GOLD, 14)
    card(s, 6.85, 2.05, 5.7, 3.85, "CONFLICT FLAG", "Example: RSI ≥ 70 while MACD is below its signal.\n\nThe report records both readings under conflicting_findings.\n\nIt does not select a winner, rank the signals, or convert them to buy/sell advice.\n\nPartial and unavailable statuses stay visible.", CYAN, 14)
    textbox(s, 0.9, 6.2, 11.5, 0.35, "Task list and task detail queries filter by the authenticated user; another user receives 404 for an inaccessible task.", 13, WHITE, True, align=PP_ALIGN.CENTER)

    # 7 — demo rehearsal
    s = base_slide(prs, "Demo plan", "A five-minute walkthrough", "Keep the demo focused on one stock and one saved report.", 7, True)
    demo = [
        ("01  RESEARCH", "Sign in; search a known ticker; select a range. Point out the actual data symbol."),
        ("02  ANALYSIS", "Show ratios, RSI/MACD, volatility/VaR/drawdown, chart overlays, and any limitation."),
        ("03  REPORT", "Generate a supervised report. Explain agent statuses, source links, and conflict flags."),
        ("04  REOPEN", "Refresh saved reports and reopen the task. Mention that another user's task is not accessible."),
        ("05  CLOSE", "State 22 backend tests pass; live providers responded in a separate check. Invite mentor feedback."),
    ]
    for i, (head, body) in enumerate(demo):
        y = 1.98 + i * 0.92
        rect(s, 0.75, y, 11.85, 0.72, PANEL)
        textbox(s, 0.98, y + 0.16, 2.0, 0.32, head, 12, GOLD, True)
        textbox(s, 3.0, y + 0.13, 9.25, 0.43, body, 13, WHITE, valign=MSO_ANCHOR.MIDDLE)
    textbox(s, 0.9, 6.72, 11.5, 0.25, "Do not show backend/.env or display provider tokens during the meeting.", 11, RED, True, align=PP_ALIGN.CENTER)

    # 8 — verification
    s = base_slide(prs, "Evidence", "What has actually been verified", "Separate automated coverage from live-provider snapshots and future operational work.", 8, True)
    card(s, 0.65, 2.05, 3.8, 3.85, "AUTOMATED", "22 backend tests passed across Milestones 1–3.\n\nIncludes deterministic formula checks, response schemas, persistence, retries, source dedupe, failure recording, conflict detection, and user isolation.", GOLD, 13)
    card(s, 4.75, 2.05, 3.8, 3.85, "LIVE SNAPSHOT", "Yahoo Finance: AAPL, 5 daily history rows, latest date Dec 10 2026, close $341.43.\n\nNewsData.io: API key accepted, 10 articles, sample publisher Benzinga.", GREEN, 13)
    card(s, 8.85, 2.05, 3.8, 3.85, "NOT CLAIMED", "A live response is not a reliability test.\n\nNo ongoing uptime monitor or provider SLA test.\n\nNo production load test.\n\nFrontend build was not part of this backend verification run.", RED, 13)
    textbox(s, 0.9, 6.2, 11.5, 0.35, "Use exact evidence; do not claim every provider request will succeed or every article is current.", 13, WHITE, True, align=PP_ALIGN.CENTER)

    # 9 — known constraints
    s = base_slide(prs, "Mentor Q&A", "Limits and future engineering choices", "Frame these as specific next-step options, not hidden defects.", 9, True)
    card(s, 0.65, 2.05, 5.85, 3.8, "CURRENT LIMITS", "Synchronous LangGraph request can be slow for broad ranges or slow providers.\n\nStartup uses create_all and one PostgreSQL constraint adjustment, not a general migration history.\n\nProvider data can be partial or delayed.", GOLD, 14)
    card(s, 6.78, 2.05, 5.85, 3.8, "POSSIBLE NEXT STEPS", "Background job queue and progress/status polling.\n\nAlembic migration baseline and deployment upgrade plan.\n\nMonitoring, structured provider telemetry, and repeatable live smoke checks.\n\nFrontend end-to-end testing.", CYAN, 14)
    textbox(s, 0.9, 6.2, 11.5, 0.35, "Ask your mentor which of these should be prioritized for the next milestone.", 14, WHITE, True, align=PP_ALIGN.CENTER)

    # 10 — Q&A
    s = base_slide(prs, "Mentor Q&A", "Questions you may be asked", "Answer directly, then point back to evidence or the relevant limitation.", 10, True)
    qas = [
        ("Is this AI-generated analysis?", "The math is deterministic. LangGraph supervises and combines agent outputs; it does not make trade decisions."),
        ("How do you know the formulas are right?", "Tests compare them to independent arithmetic and recurrence calculations, rather than testing a function against itself."),
        ("What happens when a provider is down?", "Agent results expose unavailable/partial states; workflow preparation and price stages retry, then mark the task failed if needed."),
        ("Can you deploy this as-is?", "It is a working prototype. A general migration plan, async jobs, provider monitoring, and deployment hardening remain choices before production scale."),
    ]
    for i, (q, a) in enumerate(qas):
        y = 1.98 + i * 1.15
        rect(s, 0.75, y, 11.85, 0.94, PANEL)
        textbox(s, 1.0, y + 0.13, 3.25, 0.63, q, 12, GOLD, True, valign=MSO_ANCHOR.MIDDLE)
        textbox(s, 4.35, y + 0.11, 7.95, 0.68, a, 12, WHITE, valign=MSO_ANCHOR.MIDDLE)
    prs.save(OUT_GUIDE)


if __name__ == "__main__":
    mentor_deck()
    guide_deck()
    for path, expected in (
        (OUT_MENTOR, ("Milestones 2 + 3 move the project", "22 backend tests", "NewsData.io")),
        (OUT_GUIDE, ("PRIVATE PRESENTER GUIDE", "five-minute walkthrough", "Mentor Q&A")),
    ):
        check = Presentation(path)
        assert len(check.slides) == 10, f"Unexpected slide count in {path.name}"
        all_text = " ".join(shape.text for slide in check.slides for shape in slide.shapes if shape.has_text_frame)
        for phrase in expected:
            assert phrase.casefold() in all_text.casefold(), f"Missing deck content: {phrase}"
        assert all(any(shape.has_text_frame and shape.text.strip() for shape in slide.shapes) for slide in check.slides)
        print(f"Validated {path.name}: {len(check.slides)} slides")
