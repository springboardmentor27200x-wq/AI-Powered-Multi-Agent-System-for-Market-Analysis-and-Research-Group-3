from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "Milestone-4-Slide-by-Slide-Presenter-Guide.pdf"
SLIDE_COUNT = 4
PAGE_WIDTH, PAGE_HEIGHT = letter
CONTENT_WIDTH = PAGE_WIDTH - 1.3 * inch

NAVY = colors.HexColor("#071B2D")
NAVY2 = colors.HexColor("#0C2942")
CYAN = colors.HexColor("#168F91")
MUTED = colors.HexColor("#536B7D")
PALE = colors.HexColor("#EAF3F6")
WHITE = colors.white

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="Kicker", parent=styles["Normal"], fontName="Helvetica-Bold",
    fontSize=9, leading=12, textColor=CYAN, spaceAfter=6,
))
styles.add(ParagraphStyle(
    name="SlideTitle", parent=styles["Title"], fontName="Helvetica-Bold",
    fontSize=21, leading=25, textColor=NAVY, alignment=TA_LEFT,
    spaceBefore=0, spaceAfter=7,
))
styles.add(ParagraphStyle(
    name="Timing", parent=styles["Normal"], fontName="Helvetica-Bold",
    fontSize=9, leading=12, textColor=MUTED, spaceAfter=10,
))
styles.add(ParagraphStyle(
    name="SectionHead", parent=styles["Heading2"], fontName="Helvetica-Bold",
    fontSize=12, leading=15, textColor=NAVY, spaceBefore=5, spaceAfter=5,
))
styles.add(ParagraphStyle(
    name="BodyCopy", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=9.6, leading=13.2, textColor=NAVY2, spaceAfter=5,
))
styles.add(ParagraphStyle(
    name="BulletCopy", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=9.2, leading=12.4, textColor=NAVY2, leftIndent=12,
    firstLineIndent=-9, spaceAfter=4,
))
styles.add(ParagraphStyle(
    name="TalkTrack", parent=styles["BodyText"], fontName="Helvetica",
    fontSize=10, leading=14, textColor=NAVY2,
))
styles.add(ParagraphStyle(
    name="SmallNote", parent=styles["BodyText"], fontName="Helvetica-Oblique",
    fontSize=8.5, leading=11, textColor=MUTED, spaceAfter=4,
))


def paragraph(text, style="BodyCopy"):
    return Paragraph(escape(text), styles[style])


def bullet_list(items):
    return [paragraph(f"- {item}", "BulletCopy") for item in items]


def talk_track(text):
    table = Table([[paragraph(text, "TalkTrack")]], colWidths=[CONTENT_WIDTH])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE),
        ("LINEBEFORE", (0, 0), (0, -1), 3, CYAN),
        ("LEFTPADDING", (0, 0), (-1, -1), 13),
        ("RIGHTPADDING", (0, 0), (-1, -1), 13),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    return table


def add_page_header_footer(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, PAGE_HEIGHT - 0.43 * inch, PAGE_WIDTH, 0.43 * inch, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(0.65 * inch, PAGE_HEIGHT - 0.28 * inch, "EQUISENSE AI  |  MILESTONE 4 PRESENTER GUIDE")
    canvas.setStrokeColor(colors.HexColor("#C8D6DE"))
    canvas.setLineWidth(0.6)
    canvas.line(0.65 * inch, 0.48 * inch, PAGE_WIDTH - 0.65 * inch, 0.48 * inch)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(0.65 * inch, 0.30 * inch, "Updated 30 December 2026  |  Match each page to the same-numbered slide")
    canvas.drawRightString(PAGE_WIDTH - 0.65 * inch, 0.30 * inch, f"{doc.page} / {SLIDE_COUNT}")
    canvas.restoreState()


def slide_page(number, title, timing, talk, points, extra_heading, extra_items, note=None):
    flow = [
        paragraph(f"SLIDE {number} OF {SLIDE_COUNT}", "Kicker"),
        paragraph(title, "SlideTitle"),
        paragraph(f"Suggested time: {timing}", "Timing"),
        paragraph("Suggested talk track", "SectionHead"),
        talk_track(talk),
        Spacer(1, 8),
        paragraph("Key points to cover", "SectionHead"),
        *bullet_list(points),
        paragraph(extra_heading, "SectionHead"),
        *bullet_list(extra_items),
    ]
    if note:
        flow.extend([Spacer(1, 3), paragraph(note, "SmallNote")])
    return flow


story = []
story.extend(slide_page(
    1,
    "Integrated, tested, and live",
    "40-50 seconds",
    "Good morning/afternoon. This is Milestone 4 of EquiSense AI, focused on integration, evaluation, and deployment. The result is a connected stock-research dashboard with a live hosted demo. I will briefly show how the product fits together, what the live audit verified, and what should be prioritized next.",
    [
        "The verification snapshot in this guide is from 30 December 2026.",
        "Describe the app as an informational research tool, not investment advice.",
        "Target 5-6 minutes for the slides, with an optional 1-2 minute demo.",
    ],
    "If your mentor asks",
    [
        "Is it production-ready? It is demo-ready, but backups, migrations, failover, and scaling remain follow-up work.",
    ],
))
story.append(PageBreak())

story.extend(slide_page(
    2,
    "One workflow from stock lookup to saved research",
    "60-75 seconds",
    "A user starts in the React dashboard. FastAPI handles authentication and data routes, then the research workflow combines fundamental, technical, news, and risk evidence. External providers supply market data, headlines, and chat responses; account activity and reports are persisted for later use.",
    [
        "Walk left to right across the architecture: dashboard, API, analysis workflow, providers, and stored account data.",
        "Users can search stocks, inspect charts and OHLCV history, review indicators, ask the assistant, and reopen or export saved reports.",
        "Market and news data can be delayed or temporarily unavailable because they depend on external providers.",
    ],
    "If your mentor asks",
    [
        "Why separate the components? Each layer has a clear responsibility and can be changed without rewriting the whole product.",
    ],
    "Optional cue: point out the stock search, analysis, report history, and account/watchlist areas on the dashboard.",
))
story.append(PageBreak())

story.extend(slide_page(
    3,
    "The main user flows pass on the hosted site",
    "75-90 seconds",
    "I checked the live HTTPS demo. The health endpoint and database are healthy; all four displayed indexes and all 50 Nifty 50 quotes were available. Stock search, chart and OHLCV interactions, analysis metrics, chatbot responses, saved-report reopening, and news pagination worked.",
    [
        "News initially used a stale snapshot because the server lacked its NewsData configuration. The key was installed securely, and the live site returned two fresh pages of 10 articles each.",
        "Provider paywall placeholder text is now filtered from both fresh and cached article summaries.",
        "The backend suite has 41 passing tests; frontend lint and build pass. Responsive checks found no page-level horizontal overflow at desktop, tablet, or mobile widths.",
        "There were 15 saved reports. An existing report was opened and its copy/Markdown/PDF outputs were checked without saving files or changing the clipboard.",
    ],
    "Optional live demo",
    [
        "Search RELIANCE.NS, inspect the chart and OHLCV table, ask the chatbot a short question, and open an existing saved report.",
        "Avoid generating a new report during the demo unless it is prepared; generation adds a saved record and uses external providers.",
    ],
))
story.append(PageBreak())

story.extend(slide_page(
    4,
    "Demo-ready; prioritize operational hardening next",
    "60-75 seconds",
    "The core product flows are demonstrable. The next milestone should focus on making the service more resilient, scaling longer research runs, and measuring evidence quality rather than adding more dashboard destinations.",
    [
        "Reliability: add automated backups, schema migrations, rollback steps, and provider-freshness monitoring.",
        "Scaling: run long research requests as asynchronous jobs with visible status, timeouts, and retry handling.",
        "Evaluation: measure citation correctness, provider cost, and p95 latency. The frontend build also reports a non-blocking large-bundle warning.",
    ],
    "Close with a mentor question",
    [
        "Which two priorities should lead the next milestone: reliability, asynchronous reports, or evaluation quality?",
        "Be transparent: this audit did not exercise admin/credential flows or generate a new provider-backed report.",
    ],
    "Current deployment is a single-node demonstration. Provider data may be delayed or unavailable.",
))

doc = SimpleDocTemplate(
    str(OUT),
    pagesize=letter,
    rightMargin=0.65 * inch,
    leftMargin=0.65 * inch,
    topMargin=0.70 * inch,
    bottomMargin=0.68 * inch,
    title="EquiSense AI | Milestone 4 Presenter Guide",
    author="EquiSense AI",
    subject="Four-slide mentor presentation notes updated 30 December 2026",
)
doc.build(story, onFirstPage=add_page_header_footer, onLaterPages=add_page_header_footer)
print(OUT)
