from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "EquiSense-AI-Live-Demo-Guide.pptx"
WIDTH, HEIGHT = 13.333, 7.5

NAVY = "071B2D"
NAVY_LIGHT = "0C2942"
PANEL = "12344E"
PANEL_LIGHT = "173D58"
WHITE = "F4F8FB"
MUTED = "A9BDCC"
CYAN = "42D6C5"
BLUE = "5FA8FF"
GOLD = "FFCA69"
GREEN = "7CE0A3"
RED = "FF8C8C"


def rgb(value):
    return RGBColor.from_string(value)


def text(slide, x, y, w, h, value, size=16, fg=WHITE, bold=False,
         align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, margin=0.04):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(margin)
    frame.margin_bottom = Inches(margin)
    frame.vertical_anchor = valign
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    paragraph.space_after = Pt(0)
    run = paragraph.add_run()
    run.text = value
    run.font.name = "Aptos"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = rgb(fg)
    return shape


def box(slide, x, y, w, h, fill, rounded=True, line=None):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(fill)
    if line:
        shape.line.color.rgb = rgb(line)
    else:
        shape.line.fill.background()
    if rounded:
        shape.adjustments[0] = 0.08
    return shape


def base(prs, section, title, subtitle, number):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(NAVY)
    box(slide, 0, 0, WIDTH, 0.10, CYAN, rounded=False)
    text(slide, 0.63, 0.32, 7.2, 0.22, section.upper(), 9, CYAN, True)
    text(slide, 0.62, 0.65, 12.0, 0.55, title, 26, WHITE, True)
    if subtitle:
        text(slide, 0.65, 1.23, 12.0, 0.38, subtitle, 11, MUTED)
    box(slide, 0.62, 7.04, 12.08, 0.015, PANEL_LIGHT, rounded=False)
    text(slide, 0.65, 7.10, 10.8, 0.18, "EQUISENSE AI  |  LIVE DEMO PRESENTER GUIDE", 8, MUTED)
    text(slide, 11.85, 7.08, 0.75, 0.20, f"{number:02d}", 9, MUTED, True, align=PP_ALIGN.RIGHT)
    return slide


def card(slide, x, y, w, h, heading, body, accent=CYAN, body_size=13):
    box(slide, x, y, w, h, PANEL)
    box(slide, x, y, 0.06, h, accent, rounded=False)
    text(slide, x + 0.20, y + 0.13, w - 0.38, 0.30, heading, 14, WHITE, True)
    text(slide, x + 0.20, y + 0.51, w - 0.40, h - 0.60, body, body_size, MUTED)


def cue(slide, action, say):
    box(slide, 0.65, 5.94, 12.03, 0.83, NAVY_LIGHT)
    text(slide, 0.87, 6.08, 2.25, 0.20, "ON-SCREEN ACTION", 8, CYAN, True)
    text(slide, 0.87, 6.31, 2.28, 0.30, action, 10, WHITE, True)
    box(slide, 3.30, 6.10, 0.025, 0.50, PANEL_LIGHT, rounded=False)
    text(slide, 3.55, 6.08, 0.55, 0.20, "SAY", 8, GOLD, True)
    text(slide, 4.10, 6.05, 8.25, 0.60, say, 10, WHITE)


def content_slide(prs, number, section, title, subtitle, cards, action, say):
    slide = base(prs, section, title, subtitle, number)
    positions = [
        (0.65, 1.90, 5.85, 1.77),
        (6.80, 1.90, 5.85, 1.77),
        (0.65, 3.90, 5.85, 1.77),
        (6.80, 3.90, 5.85, 1.77),
    ]
    for (heading, body, accent), (x, y, w, h) in zip(cards, positions):
        card(slide, x, y, w, h, heading, body, accent)
    cue(slide, action, say)
    return slide


prs = Presentation()
prs.slide_width = Inches(WIDTH)
prs.slide_height = Inches(HEIGHT)

# 1 - Cover
slide = prs.slides.add_slide(prs.slide_layouts[6])
slide.background.fill.solid()
slide.background.fill.fore_color.rgb = rgb(NAVY)
box(slide, 0, 0, 0.17, HEIGHT, CYAN, rounded=False)
text(slide, 0.95, 0.70, 8.8, 0.28, "EQUISENSE AI  /  PRESENTER RUNBOOK", 10, CYAN, True)
text(slide, 0.95, 1.28, 11.1, 1.35, "A confident, clear\nlive product demo", 35, WHITE, True)
text(slide, 1.0, 2.90, 10.5, 0.58,
     "A step-by-step guide to show the research journey, explain the evidence, and handle live-data surprises.",
     16, MUTED)
flow = [
    (1.0, "SIGN IN", BLUE),
    (3.85, "RESEARCH", CYAN),
    (6.70, "INTERPRET", GOLD),
    (9.55, "SAVE + SHARE", GREEN),
]
for x, label, accent in flow:
    box(slide, x, 4.10, 2.35, 0.68, PANEL)
    box(slide, x, 4.10, 0.06, 0.68, accent, rounded=False)
    text(slide, x + 0.15, 4.29, 2.08, 0.25, label, 12, WHITE, True, align=PP_ALIGN.CENTER)
for x in (3.42, 6.27, 9.12):
    text(slide, x, 4.24, 0.30, 0.35, ">", 18, CYAN, True, align=PP_ALIGN.CENTER)
box(slide, 1.0, 5.22, 10.9, 0.85, NAVY_LIGHT)
text(slide, 1.25, 5.42, 10.35, 0.42,
     "Target: 8-10 minutes  |  Audience: mentor, reviewer, or project stakeholder",
     15, WHITE, True, align=PP_ALIGN.CENTER)
text(slide, 1.0, 7.10, 10.4, 0.18, "DEMO URL  https://equisense-https-gateway.t0xdknj9kt40w.ap-south-1.cs.amazonlightsail.com/", 8, MUTED)
text(slide, 11.85, 7.08, 0.75, 0.20, "01", 9, MUTED, True, align=PP_ALIGN.RIGHT)

# 2 - Story
slide = base(prs, "Start with the story", "Show one complete journey, not every feature",
             "The audience should leave knowing what the product does, what evidence it shows, and where its limits are.", 2)
story = [
    (0.65, "1  ASK", "Choose a ticker and a time window.", BLUE),
    (3.75, "2  EXPLORE", "Review market history and calculated measures.", CYAN),
    (6.85, "3  EXPLAIN", "Compare four research-agent perspectives.", GOLD),
    (9.95, "4  KEEP", "Save the report and inspect its sources.", GREEN),
]
for x, heading, body, accent in story:
    card(slide, x, 2.45, 2.75, 2.00, heading, body, accent, 12)
text(slide, 0.95, 4.85, 11.4, 0.55,
     "Opening line: “EquiSense brings market data and several analysis perspectives into one saved research workflow.”",
     15, WHITE, True, align=PP_ALIGN.CENTER)
cue(slide, "Set the goal in one sentence.", "I will research one company, inspect the evidence, and show how the report is saved.")

# 3 - Preparation checklist
content_slide(
    prs, 3, "Before the meeting", "Prepare the session before screen sharing",
    "Spend five minutes on setup so the live demo stays focused and you never need to reveal a real account.",
    [
        ("ACCOUNT", "Use a prepared demo account or create one beforehand with test-only details. Sign in and confirm the dashboard opens.", BLUE),
        ("DATA", "Check the live page and /health shortly before presenting. Verify the selected ticker returns data; provider availability can change.", CYAN),
        ("BROWSER", "Open the deployed HTTPS URL, sign in, close unrelated tabs, set a readable zoom, and keep the cursor visible.", GOLD),
        ("SAFETY", "Do not show passwords, tokens, API keys, personal watchlists, or private browser notifications. Never use a real financial account.", GREEN),
    ],
    "Open the page and confirm the dashboard is ready.",
    "I have prepared the session in advance. The demo uses delayed provider data and is for research demonstration, not investment advice.",
)

# 4 - Run of show
slide = base(prs, "Run of show", "A simple 9-minute route through the product",
             "Use the optional items only if the audience is interested and time permits.", 4)
timeline = [
    ("0:00", "Purpose + sign in", "30 sec", BLUE),
    ("0:30", "Dashboard orientation", "45 sec", CYAN),
    ("1:15", "Search + price history", "2 min", BLUE),
    ("3:15", "Analysis + risk", "1.5 min", GOLD),
    ("4:45", "Generate + inspect report", "2.5 min", GREEN),
    ("7:15", "Watchlist + close", "1 min", CYAN),
]
for i, (start, name, duration, accent) in enumerate(timeline):
    y = 1.95 + i * 0.60
    box(slide, 0.80, y, 11.75, 0.47, PANEL)
    box(slide, 0.80, y, 0.07, 0.47, accent, rounded=False)
    text(slide, 1.02, y + 0.10, 1.00, 0.22, start, 11, accent, True)
    text(slide, 2.15, y + 0.10, 7.3, 0.22, name, 12, WHITE, True)
    text(slide, 10.60, y + 0.10, 1.55, 0.22, duration, 10, MUTED, align=PP_ALIGN.RIGHT)
text(slide, 0.95, 5.85, 11.35, 0.48,
     "Optional: assistant chat (1 min)  |  Q&A (2-3 min)  |  Skip repeated provider retries",
     12, GOLD, True, align=PP_ALIGN.CENTER)
cue(slide, "Keep the pace; move on after one useful observation.", "I will focus on one stock so we can follow the whole path from data to saved report.")

# 5 - Authentication
content_slide(
    prs, 5, "Live demo  /  step 1", "Sign in and frame the task",
    "The login/register screen is the entry point; avoid spending demo time typing credentials.",
    [
        ("DO", "Sign in with the prepared demo account. If necessary, switch to Register and use a test-only email and username.", BLUE),
        ("SAY", "“This is a user-scoped workspace. Saved reports and watchlists belong to the signed-in account.”", CYAN),
        ("SHOW", "After login, point out the welcome area and the dashboard. Avoid reading out account details.", GOLD),
        ("SKIP IF", "Login fails: do not retry repeatedly. Use the prepared fallback account or switch to the backup screenshots/recording.", RED),
    ],
    "Sign in; land on /dashboard.",
    "The account lets the app keep personal research history and saved stocks separate between users.",
)

# 6 - Dashboard orientation
content_slide(
    prs, 6, "Live demo  /  step 2", "Orient the audience in 30 seconds",
    "Point to the major regions; do not explain every number before choosing a stock.",
    [
        ("TOP", "Brand, theme control, and signed-in session. The market strip shows delayed index quotes when available.", BLUE),
        ("LEFT", "Nifty 50 quick view, filter, NSE/BSE choice, and the user's watchlist or recent-stock history.", CYAN),
        ("WORKSPACE", "Ticker search, popular exchange lists, chart-range controls, and Research action.", GOLD),
        ("BELOW", "Snapshot, chart and OHLCV table, financial/quantitative analysis, supervised report, and company news.", GREEN),
    ],
    "Use the visible labels to orient; then go to ticker search.",
    "The dashboard combines quick navigation with a deeper research workspace for the selected symbol.",
)

# 7 - Search and market data
content_slide(
    prs, 7, "Live demo  /  step 3", "Research one familiar ticker",
    "Choose a company the audience recognizes and make the exchange explicit.",
    [
        ("PREFERRED ROUTE", "Use Popular NSE to choose a familiar Nifty 50 company, or enter RELIANCE.NS. Select Last 3 months, then click Research.", BLUE),
        ("ALTERNATE", "Use Popular BSE or enter a supported .BO symbol if the audience prefers BSE. The app may show corresponding NSE history when BSE history is insufficient.", CYAN),
        ("POINT OUT", "The snapshot shows price/change and available volume. The chart identifies its range, observation count, and source/listing.", GOLD),
        ("BE HONEST", "If the provider is slow, delayed, or missing fields, say so. Try one alternate supported listing or use the prepared screenshot.", RED),
    ],
    "Choose a ticker, set a range, click Research once.",
    "The values are provider-sourced historical market data; delayed or incomplete data is possible.",
)

# 8 - Analysis
content_slide(
    prs, 8, "Live demo  /  step 4", "Explain the measures without making a prediction",
    "Scroll from the snapshot to Financial and quantitative analysis; use one example from each group.",
    [
        ("FUNDAMENTALS", "Trailing P/E, price/book, and return on equity when provider inputs are available.", BLUE),
        ("TECHNICAL", "RSI and MACD, with moving averages and price indicators based on daily closes.", CYAN),
        ("RISK", "Historical volatility, daily historical VaR, and maximum drawdown describe observed variation, not future loss limits.", GOLD),
        ("DATA LIMITS", "Unavailable values remain unavailable; note the method and limitations instead of filling gaps with guesses.", RED),
    ],
    "Choose one metric; explain its meaning and limitation.",
    "These are descriptive measures from available historical/provider data, not a buy or sell recommendation.",
)

# 9 - Report generation
content_slide(
    prs, 9, "Live demo  /  step 5", "Generate the supervised research report",
    "The report workflow can take longer than a simple chart request because it combines agent outputs and provider data.",
    [
        ("ACTION", "Scroll to Supervised research report and click Generate report once. Keep the selected ticker and period visible.", BLUE),
        ("WORKFLOW", "Explain that the workflow coordinates fundamental, technical, news-sentiment, and risk/conflict analysis.", CYAN),
        ("WAIT", "Let the button/loading state complete. Avoid repeated clicks or refreshing while the request is running.", GOLD),
        ("OUTCOME", "The report is saved for the user and appears in Saved reports. A partial data run may still be informative if limitations are shown.", GREEN),
    ],
    "Generate one report and narrate the four perspectives while it runs.",
    "This step combines the available agent evidence and stores a report that can be reopened later.",
)

# 10 - Report quality and export
content_slide(
    prs, 10, "Live demo  /  step 6", "Inspect status, evidence, and export",
    "Spend more time on traceability and limitations than on reading every report paragraph.",
    [
        ("STATUS", "Point out Complete data run or Partial data run, workflow label, and the directional reading. These describe the run, not certainty.", BLUE),
        ("EVIDENCE", "Compare agent summaries, positive signals, risks/conflicts, coverage note, and data limitations.", CYAN),
        ("SOURCES", "Open View underlying metrics and source details. Show source links and retrieval/publication context when present.", GOLD),
        ("EXPORT", "Use Download PDF or Download .MD. Explain that a link being present does not itself prove the source supports every claim.", GREEN),
    ],
    "Open one source detail; show one export option.",
    "The report makes evidence and gaps visible; source links still need human review for whether they support a claim.",
)

# 11 - Watchlist and recent stocks
content_slide(
    prs, 11, "Live demo  /  step 7", "Show how the workspace keeps useful research",
    "Demonstrate one persistence feature, not every portfolio action.",
    [
        ("SAVE", "Use + Watchlist from the selected stock's Market snapshot. Confirm the saved state changes.", BLUE),
        ("RETURN", "Point to Watchlist and Recent in Your stocks. Recent research can be reopened from the sidebar.", CYAN),
        ("REOPEN", "Select the saved stock to open its research again; watchlist links open a dashboard tab for that symbol.", GOLD),
        ("PRIVACY", "Saved content is account-scoped. Do not display another user's or a personal account's watchlist.", GREEN),
    ],
    "Add one stock to the watchlist and point to its entry.",
    "The watchlist is a shortcut back to research; it is not a brokerage portfolio or a trading feature.",
)

# 12 - Optional assistant
content_slide(
    prs, 12, "Optional  /  if time and provider are available", "Use the assistant as a short educational extra",
    "Keep this optional: chat availability depends on server-side provider configuration.",
    [
        ("TRY", "Ask a general question such as “What do RSI and MACD mean?” or ask about the saved report.", BLUE),
        ("CONNECT", "The assistant can use the current user's saved report context when relevant.", CYAN),
        ("BOUNDARY", "Keep it educational. Do not ask for personalized investment advice or imply the answer is verified.", GOLD),
        ("FALLBACK", "If chat is unavailable, state that the optional AI provider is not configured/reachable and continue to the close.", RED),
    ],
    "Ask one educational question only if the chat is ready.",
    "The assistant is an optional explanation aid; it does not replace checking the underlying report.",
)

# 13 - Recovery plan
content_slide(
    prs, 13, "Presenter recovery plan", "If live data surprises you, narrate and move forward",
    "A calm, transparent fallback is better than repeatedly retrying or presenting stale data as live.",
    [
        ("PAGE / LOGIN", "Refresh once. If sign-in still fails, stop and use the prepared demo account or the backup recording.", BLUE),
        ("QUOTE / NEWS", "Try one alternate NSE/BSE listing or a shorter range. If still unavailable, explain provider limits and show the prepared screenshot.", GOLD),
        ("PARTIAL REPORT", "Show available agent results and explicitly name the limitation. Do not describe partial output as complete.", CYAN),
        ("SLOW REPORT / CHAT", "Wait for the current action. Skip optional chat; switch to a prepared report screenshot if needed.", RED),
    ],
    "State the fallback briefly and keep the story moving.",
    "External providers can be delayed or unavailable; the UI should show gaps rather than invent values.",
)

# 14 - Architecture talk track
slide = base(prs, "If asked  /  architecture", "Explain the system in one breath",
             "Only go deeper if the audience asks how the demo is put together.", 14)
architecture = [
    (0.72, "BROWSER", "React dashboard\nUser actions + charts", BLUE),
    (3.15, "API", "FastAPI\nAuth + validation", CYAN),
    (5.58, "RESEARCH", "Supervised workflow\nFour analysis agents", GOLD),
    (8.01, "PROVIDERS", "Market + news\nOptional chat", GREEN),
    (10.44, "STORAGE", "User records\nSaved reports", BLUE),
]
for x, heading, body, accent in architecture:
    card(slide, x, 2.55, 2.15, 1.75, heading, body, accent, 11)
for x in (2.87, 5.30, 7.73, 10.16):
    text(slide, x, 3.20, 0.25, 0.32, ">", 18, CYAN, True, align=PP_ALIGN.CENTER)
box(slide, 0.82, 4.72, 11.70, 0.76, NAVY_LIGHT)
text(slide, 1.05, 4.92, 11.20, 0.35,
     "Short explanation: “The browser calls the API; the workflow combines provider evidence and saves a user-scoped report.”",
     14, WHITE, True, align=PP_ALIGN.CENTER)
cue(slide, "Trace one request from browser to saved report.", "The live AWS demo serves the API and frontend on one site; user data is persisted on the app instance.")

# 15 - Questions and honest answers
content_slide(
    prs, 15, "Questions  /  answer with precision", "Three questions you are likely to get",
    "Use these responses as a starting point; be clear about what is measured and what is not.",
    [
        ("“IS THIS REAL-TIME?”", "No. Market data is delayed daily data from external providers; show the displayed as-of/source information.", BLUE),
        ("“DOES IT TELL ME WHAT TO BUY?”", "No. It summarizes available data and indicators for research; it is not personalized investment advice.", CYAN),
        ("“WHY IS A VALUE MISSING?”", "Provider inputs can be absent, stale, or unavailable. The app should show that limitation instead of fabricating a value.", GOLD),
        ("“IS IT PRODUCTION-SCALE?”", "It is a live demo, but not a high-availability production system. Backups, failover, migrations, and provider reliability remain important work.", RED),
    ],
    "Answer directly, then return to the visible evidence.",
    "I distinguish what the application demonstrates from what still needs operational hardening.",
)

# 16 - Closing
slide = base(prs, "Close", "Close with the user outcome and invite questions",
             "Leave the audience with one clear summary and a concrete next step.", 16)
box(slide, 0.90, 2.05, 11.55, 1.35, PANEL)
text(slide, 1.20, 2.34, 10.95, 0.74,
     "Ticker  ->  evidence  ->  supervised report  ->  saved research",
     23, WHITE, True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
card(slide, 0.90, 3.78, 5.55, 1.35, "TAKEAWAY",
     "One workspace connects market history, quantitative measures, news, risk, and a traceable saved report.", CYAN, 12)
card(slide, 6.88, 3.78, 5.55, 1.35, "NEXT QUESTIONS",
     "Ask which improvement matters most next: asynchronous research, stronger evaluation, or operational resilience.", GOLD, 12)
text(slide, 1.05, 5.50, 11.25, 0.42,
     "Closing line: “EquiSense helps organize market research; it does not replace independent judgment.”",
     15, WHITE, True, align=PP_ALIGN.CENTER)
cue(slide, "Pause for questions.", "Thank you. Which improvement would you prioritize for the next iteration?")

prs.save(OUT)
print(f"Created {OUT} ({len(prs.slides)} slides)")
