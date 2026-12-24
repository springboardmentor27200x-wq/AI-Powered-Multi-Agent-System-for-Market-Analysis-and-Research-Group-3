
from io import BytesIO
import json
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    LongTable,
    TableStyle,
    HRFlowable,
)



def safe_text(value):
    """Convert values into text that ReportLab can display safely."""
    if value is None:
        return "Not available"

    if isinstance(value, (dict, list)):
        value = json.dumps(value, indent=2, default=str)

    text = str(value)

    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
        "\u2022": "-",
        "\u20b9": "INR ",
        "\u00a0": " ",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    return text.encode("latin-1", errors="replace").decode("latin-1")


def add_section(story, title, content, styles):
    """Add a titled section to the PDF."""
    story.append(Spacer(1, 10))
    story.append(Paragraph(escape(title), styles["SectionHeading"]))
    story.append(HRFlowable(width="100%", color=colors.HexColor("#D8DEE9")))
    story.append(Spacer(1, 6))

    if content is None:
        content = "Not available"

    if isinstance(content, (dict, list)):
        content = json.dumps(content, indent=2, default=str)

    formatted = escape(safe_text(content)).replace("\n", "<br/>")
    story.append(Paragraph(formatted, styles["BodyTextCustom"]))



def add_key_value_table(story, data, styles):
    """Display dictionary data in a table that can span multiple pages."""

    if not isinstance(data, dict) or not data:
        story.append(
            Paragraph(
                "No data available.",
                styles["BodyTextCustom"]
            )
        )
        return

    rows = [
        [
            Paragraph("Metric", styles["TableCell"]),
            Paragraph("Value", styles["TableCell"]),
        ]
    ]

    for key, value in data.items():

        if isinstance(value, (dict, list)):
            value = json.dumps(
                value,
                indent=2,
                default=str
            )

        key_text = escape(safe_text(key))

        value_text = escape(
            safe_text(value)
        ).replace("\n", "<br/>")

        rows.append([
            Paragraph(key_text, styles["TableCell"]),
            Paragraph(value_text, styles["TableCell"]),
        ])

    table = LongTable(
        rows,
        colWidths=[60 * mm, 110 * mm],
        repeatRows=1,
        splitByRow=1,
        splitInRow=1,
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0),
         colors.HexColor("#243B53")),

        ("TEXTCOLOR", (0, 0), (-1, 0),
         colors.white),

        ("GRID", (0, 0), (-1, -1),
         0.4, colors.HexColor("#D8DEE9")),

        ("VALIGN", (0, 0), (-1, -1), "TOP"),

        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            colors.HexColor("#F4F7FA"),
        ]),

        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    story.append(table)



def generate_research_pdf(research_data: dict) -> bytes:
    """
    Generate a downloadable PDF from the complete research API response.
    Returns PDF file contents as bytes.
    """

    if not isinstance(research_data, dict):
        raise ValueError("Research data must be a dictionary.")

    report = (
        research_data.get("report")
        or research_data.get("final_report")
        or {}
    )
    
    period = (
    report.get("period")
    or research_data.get("period")
    or {}
)
    start_date = (
    research_data.get("start")
    or period.get("start")
    or "Not specified"
)

    end_date = (
    research_data.get("end")
    or period.get("end")
    or "Not specified"
)


    if not isinstance(report, dict):
        report = {}

    # Support both nested report responses and full graph state responses.
    ai = report.get("ai_analysis") or {}
    if not isinstance(ai, dict):
        ai = {}

    fundamental = (
        research_data.get("fundamental_result")
        or report.get("fundamental_result")
        or report.get("fundamental_analysis")
        or {}
    )

    technical = (
        research_data.get("technical_result")
        or report.get("technical_result")
        or report.get("technical_analysis")
        or {}
    )

    
    news = (
    research_data.get("news_result")
    or report.get("news_result")
    or report.get("news_and_sentiment")
    or report.get("news_analysis")
    or {}
)


    risk = (
    research_data.get("risk_result")
    or report.get("risk_result")
    or report.get("risk_assessment")
    or report.get("risk_analysis")
    or {}
)

    conflicts = report.get("conflicting_findings") or {}
    sources = report.get("sources") or []

    symbol = (
        research_data.get("symbol")
        or report.get("symbol")
        or "Stock"
    )

    

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"{symbol} Stock Research Report",
        author="Multi-Agent Stock Research Analyst",
    )

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ReportTitle",
        parent=styles["Title"],
        fontSize=21,
        leading=27,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#17365D"),
        spaceAfter=10,
    ))

    styles.add(ParagraphStyle(
        name="SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#17365D"),
        spaceBefore=8,
        spaceAfter=6,
    ))

    styles.add(ParagraphStyle(
        name="BodyTextCustom",
        parent=styles["BodyText"],
        fontSize=9,
        leading=14,
        spaceAfter=5,
        wordWrap="CJK",
    ))

    
    styles.add(ParagraphStyle(
    name="TableCell",
    parent=styles["BodyText"],
    fontSize=8,
    leading=11,
    wordWrap="CJK",
    splitLongWords=1,
))


    story = []

    # Cover heading
    story.append(Paragraph(
        "MULTI-AGENT STOCK RESEARCH ANALYST",
        styles["ReportTitle"],
    ))

    story.append(Paragraph(
        f"Research Report: {escape(safe_text(symbol))}",
        styles["Heading2"],
    ))

    
    story.append(Paragraph(
    f"Analysis Period: {escape(safe_text(start_date))} to "
    f"{escape(safe_text(end_date))} (exclusive). Risk uses daily prices.",
    styles["BodyTextCustom"],
))


    story.append(Paragraph(
        "Gemini analysis" if ai.get("status") == "completed" else "Calculated summary without Gemini",
        styles["BodyTextCustom"],
    ))

    # Executive summary
    add_section(
        story,
        "1. Executive Summary",
        ai.get("executive_summary", "Not available"),
        styles,
    )

    # AI interpretations
    interpretations = [
        ("2. Fundamental Analysis Interpretation", "fundamental_interpretation"),
        ("3. Technical Analysis Interpretation", "technical_interpretation"),
        ("4. News and Sentiment Interpretation", "news_interpretation"),
        ("5. Risk Analysis Interpretation", "risk_interpretation"),
    ]

    for title, key in interpretations:
        add_section(story, title, ai.get(key, "Not available"), styles)

    # Raw agent data
    for title, data in [
        ("6. Fundamental Analysis Data", fundamental),
        ("7. Technical Analysis Data", technical),
        ("8. News Analysis Data", news),
        ("9. Risk Analysis Data", risk),
    ]:
        story.append(Spacer(1, 8))
        story.append(Paragraph(escape(title), styles["SectionHeading"]))
        add_key_value_table(story, data, styles)

    # Conflicting findings
    add_section(
        story,
        "10. Conflicting Findings",
        conflicts,
        styles,
    )

    # Overall assessment
    add_section(
        story,
        "11. Overall Assessment",
        ai.get("overall_assessment", "Not available"),
        styles,
    )

    # Limitations
    add_section(
        story,
        "12. Limitations",
        ai.get("limitations", "Refer to the original research data and source limitations."),
        styles,
    )

    # Sources
    story.append(Spacer(1, 10))
    story.append(Paragraph("13. Research Sources", styles["SectionHeading"]))

    if sources:
        for index, source in enumerate(sources, start=1):
            if isinstance(source, dict):
                title = source.get("title") or source.get("name") or "Source"
                url = source.get("url") or source.get("link") or ""
            else:
                title = "Source"
                url = str(source)

            safe_url = safe_text(url)
            safe_title = safe_text(title)

            if safe_url.startswith(("https://", "http://")):
                link = (
                    f'<link href="{escape(safe_url, {chr(34): "&quot;"})}" '
                    f'color="blue">{escape(safe_url)}</link>'
                )
                story.append(Paragraph(
                    f"{index}. {escape(safe_title)} - {link}",
                    styles["BodyTextCustom"],
                ))
            else:
                story.append(Paragraph(
                    f"{index}. {escape(safe_title)}: {escape(safe_url)}",
                    styles["BodyTextCustom"],
                ))
    else:
        story.append(Paragraph("No sources available.", styles["BodyTextCustom"]))

    def add_page_number(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(18 * mm, 10 * mm, "AI Stock Research Report")
        canvas.drawRightString(
            A4[0] - 18 * mm,
            10 * mm,
            f"Page {doc.page}",
        )
        canvas.restoreState()

    document.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number,
    )

    pdf_bytes = buffer.getvalue()
    buffer.close()

    return pdf_bytes
