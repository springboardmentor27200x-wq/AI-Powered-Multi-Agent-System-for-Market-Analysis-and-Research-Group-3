from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "Milestone-4-Mentor-Status.pptx"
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


def rect(slide, x, y, w, h, fill, radius=True):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color(fill)
    shape.line.fill.background()
    if radius:
        shape.adjustments[0] = 0.08
    return shape


def base_slide(prs, section, title, subtitle, number):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color(NAVY)
    rect(slide, 0, 0, W, 0.12, CYAN, False)
    textbox(slide, 0.62, 0.34, 7.0, 0.25, section.upper(), 10, CYAN, True)
    textbox(slide, 0.62, 0.70, 12.0, 0.55, title, 26, WHITE, True)
    textbox(slide, 0.65, 1.31, 12.0, 0.38, subtitle, 12, MUTED)
    rect(slide, 0.62, 7.08, 12.08, 0.015, PANEL2, False)
    textbox(slide, 0.65, 7.15, 10.8, 0.18, "EQUISENSE AI  |  MILESTONE 4 STATUS", 8, MUTED)
    textbox(slide, 11.8, 7.12, 0.8, 0.22, f"{number:02d}", 9, MUTED, True, align=PP_ALIGN.RIGHT)
    return slide


def card(slide, x, y, w, h, heading, body, accent=CYAN, body_size=13):
    rect(slide, x, y, w, h, PANEL)
    rect(slide, x, y, 0.07, h, accent, False)
    textbox(slide, x + 0.22, y + 0.17, w - 0.42, 0.32, heading, 15, WHITE, True)
    textbox(slide, x + 0.22, y + 0.59, w - 0.42, h - 0.70, body, body_size, MUTED)


def pill(slide, x, y, w, label, fill, fg=NAVY):
    rect(slide, x, y, w, 0.35, fill)
    textbox(slide, x + 0.03, y + 0.02, w - 0.06, 0.28, label, 10, fg, True,
            align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)


prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)

# 1 - Cover
slide = prs.slides.add_slide(prs.slide_layouts[6])
slide.background.fill.solid()
slide.background.fill.fore_color.rgb = color(NAVY)
rect(slide, 0, 0, 0.17, H, CYAN, False)
textbox(slide, 0.95, 0.75, 8.5, 0.28, "EQUISENSE AI  /  MILESTONE 4 MENTOR UPDATE", 11, CYAN, True)
textbox(slide, 0.95, 1.42, 10.8, 1.35, "Integrated, tested,\nand live", 36, WHITE, True)
textbox(slide, 1.0, 3.10, 10.0, 0.45,
        "Integration, evaluation and deployment  |  30 December 2026", 16, MUTED)
pill(slide, 1.0, 4.02, 1.85, "LIVE DEMO", CYAN)
pill(slide, 3.02, 4.02, 2.45, "41 BACKEND TESTS", GOLD)
pill(slide, 5.64, 4.02, 2.30, "AUDIT FIXES DEPLOYED", GREEN)
rect(slide, 1.0, 4.85, 10.9, 1.22, NAVY2)
textbox(slide, 1.28, 5.10, 10.3, 0.75,
        "A stock-research dashboard with live market data, multi-agent analysis, saved reports, and a verified hosted release.",
        16, WHITE, valign=MSO_ANCHOR.MIDDLE)
textbox(slide, 1.0, 7.12, 10, 0.18, "EQUISENSE AI  |  MENTOR STATUS DECK", 8, MUTED)
textbox(slide, 11.8, 7.12, 0.8, 0.22, "01", 9, MUTED, True, align=PP_ALIGN.RIGHT)

# 2 - Integrated product
slide = base_slide(
    prs, "Milestone 4 integration",
    "One workflow from stock lookup to saved research",
    "The milestone connects the dashboard, API, analysis workflow, providers, and persistent account data.",
    2,
)
nodes = [
    (0.65, "React dashboard", "Search, charts,\nOHLCV and exports", BLUE),
    (3.05, "FastAPI", "Auth, market, news,\nportfolio and reports", CYAN),
    (5.45, "Analysis workflow", "Fundamental, technical,\nnews and risk agents", GOLD),
    (7.85, "Providers", "Yahoo Finance,\nNewsData.io and Groq", GREEN),
    (10.25, "Persistent data", "Profile, watchlist,\nactivity and reports", BLUE),
]
for x, heading, body, accent in nodes:
    rect(slide, x, 2.55, 2.05, 1.52, PANEL)
    rect(slide, x, 2.55, 2.05, 0.08, accent, False)
    textbox(slide, x + 0.08, 2.83, 1.89, 0.32, heading, 13, WHITE, True, align=PP_ALIGN.CENTER)
    textbox(slide, x + 0.10, 3.27, 1.85, 0.62, body, 10, MUTED, align=PP_ALIGN.CENTER)
for x in (2.70, 5.10, 7.50, 9.90):
    textbox(slide, x, 3.08, 0.30, 0.35, ">", 18, CYAN, True, align=PP_ALIGN.CENTER)

card(slide, 0.65, 4.52, 3.8, 1.52, "RESEARCH", "Select a stock, inspect price history and OHLCV, then review quantitative signals.", CYAN, 12)
card(slide, 4.75, 4.52, 3.8, 1.52, "EXPLAIN", "Ask the research assistant about market concepts and saved findings.", BLUE, 12)
card(slide, 8.85, 4.52, 3.8, 1.52, "PERSIST & SHARE", "Keep activity and watchlists; reopen reports and export summaries.", GREEN, 12)

# 3 - Live audit evidence
slide = base_slide(
    prs, "Live audit",
    "The main user flows pass on the hosted site",
    "Live HTTPS checks completed on 30 December 2026; no page-level errors remained after fixes.",
    3,
)
card(slide, 0.65, 2.00, 5.85, 1.58,
     "HEALTH & MARKET",
     "Health and database: OK. Four indexes and all 50 Nifty 50 quotes were available.",
     GREEN, 12)
card(slide, 6.78, 2.00, 5.85, 1.58,
     "STOCK & ANALYSIS",
     "AAPL search and RELIANCE.NS selection passed. Chart, OHLCV, 8 metrics and quantitative agents rendered.",
     CYAN, 12)
card(slide, 0.65, 3.84, 5.85, 1.58,
     "NEWS & CHAT",
     "Added the missing NewsData configuration. Fresh 10+10 article pagination works; placeholder summaries are filtered. Groq chat replied.",
     BLUE, 12)
card(slide, 6.78, 3.84, 5.85, 1.58,
     "REPORTS & ACCOUNT",
     "15 saved reports; an existing report opened and export outputs generated. Profile, activity and watchlist passed.",
     GOLD, 12)
rect(slide, 0.65, 5.78, 11.98, 0.70, NAVY2)
textbox(slide, 0.88, 5.96, 11.50, 0.32,
        "41 backend tests passed  |  frontend lint/build passed  |  no horizontal overflow at desktop, tablet or mobile widths",
        12, WHITE, True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)

# 4 - Remaining work
slide = base_slide(
    prs, "Next milestone",
    "Demo-ready; prioritize operational hardening next",
    "The remaining work is reliability, scale, and evidence quality rather than discovering core product flows.",
    4,
)
card(slide, 0.65, 2.00, 3.8, 2.05,
     "RELIABILITY",
     "Add automated backups, migration and rollback procedures, and provider-freshness monitoring.",
     GOLD, 12)
card(slide, 4.75, 2.00, 3.8, 2.05,
     "SCALING",
     "Move long research runs to asynchronous jobs with visible status, timeout and retry handling.",
     CYAN, 12)
card(slide, 8.85, 2.00, 3.8, 2.05,
     "EVALUATION",
     "Measure citation correctness, provider cost and p95 latency; address the non-blocking large-bundle warning.",
     BLUE, 12)
rect(slide, 0.65, 4.37, 11.98, 0.74, NAVY2)
textbox(slide, 0.90, 4.56, 11.48, 0.34,
        "Audit boundary: admin/credential flows and a new provider-backed report were not exercised.",
        12, MUTED, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
rect(slide, 0.65, 5.38, 11.98, 0.98, PANEL)
textbox(slide, 0.90, 5.55, 11.48, 0.28, "MENTOR INPUT", 10, CYAN, True, align=PP_ALIGN.CENTER)
textbox(slide, 0.90, 5.90, 11.48, 0.32,
        "Which two priorities should lead the next milestone: reliability, async reports, or evaluation quality?",
        14, WHITE, True, align=PP_ALIGN.CENTER)

prs.save(OUT)
print(OUT)
