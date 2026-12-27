"""Enterprise EquityLens PDF Report Exporter for Persisted Comprehensive Workflows.

Generates institutional equity research PDF documents directly on demand from
validated persisted PostgreSQL JSONB payloads without invoking Gemini, LangGraph,
or external data providers. Supports both legacy (sup-v1-m3) and grounded (sup-v2-grounded)
report formats.
"""

import datetime
import io
import os
import re
from html import escape
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from backend.app.db import models
from backend.app.services.orchestration.report_synthesis import ConsolidatedResearchReportSchema
from backend.app.services.provider_governance import is_synthetic_source

NAVY = colors.HexColor("#172B45")
BLUE = colors.HexColor("#285B9E")
TEXT_MAIN = colors.HexColor("#182B42")
TEXT_MUTED = colors.HexColor("#64748B")
BORDER = colors.HexColor("#DCE2E9")
BG_LIGHT = colors.HexColor("#F5F7FA")
POSITIVE_BG = colors.HexColor("#ECFDF5")
POSITIVE_FG = colors.HexColor("#21865B")
NEGATIVE_BG = colors.HexColor("#FEF2F2")
NEGATIVE_FG = colors.HexColor("#C43D3D")
WARN_BG = colors.HexColor("#FFFBEB")
WARN_FG = colors.HexColor("#B7791F")

_FONT_REG = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"
_FONT_ITAL = "Helvetica-Oblique"
_SUPPORTS_RUPEE = False
_FONTS_INITIALIZED = False


def _ensure_pdf_fonts() -> None:
    global _FONT_REG, _FONT_BOLD, _FONT_ITAL, _SUPPORTS_RUPEE, _FONTS_INITIALIZED
    if _FONTS_INITIALIZED:
        return
    _FONTS_INITIALIZED = True

    font_candidates = [
        ("EquitySans", "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/segoeuii.ttf"),
        ("EquityCalibri", "C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/calibrib.ttf", "C:/Windows/Fonts/calibrii.ttf"),
        ("EquityArial", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/ariali.ttf"),
        ("EquityDejaVu", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"),
    ]
    for fam, reg_path, bold_path, ital_path in font_candidates:
        if os.path.exists(reg_path) and os.path.exists(bold_path):
            try:
                reg_name = fam
                bold_name = f"{fam}-Bold"
                ital_name = f"{fam}-Italic" if os.path.exists(ital_path) else reg_name
                reg_ttf = TTFont(reg_name, reg_path)
                pdfmetrics.registerFont(reg_ttf)
                pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                if os.path.exists(ital_path):
                    pdfmetrics.registerFont(TTFont(ital_name, ital_path))
                pdfmetrics.registerFontFamily(
                    fam,
                    normal=reg_name,
                    bold=bold_name,
                    italic=ital_name,
                    boldItalic=bold_name,
                )
                _FONT_REG = reg_name
                _FONT_BOLD = bold_name
                _FONT_ITAL = ital_name
                _SUPPORTS_RUPEE = 0x20B9 in getattr(reg_ttf.face, "charWidths", {})
                return
            except Exception:
                continue


class ReportPayloadError(ValueError):
    """Raised when a workflow has no valid, complete persisted report suitable for export."""


def validate_stored_consolidated_report(wf: models.WorkflowExecution) -> ConsolidatedResearchReportSchema:
    """Validates persisted JSONB report sections strictly against ConsolidatedResearchReportSchema."""
    status_upper = str(wf.execution_status or "").upper()
    if status_upper not in ("COMPLETED", "PARTIAL"):
        raise ReportPayloadError(
            f"Workflow '{wf.workflow_id}' has status '{status_upper}' and does not contain a finalized exportable report."
        )
    if not wf.consolidated_report or not isinstance(wf.consolidated_report, dict):
        raise ReportPayloadError(
            f"Workflow '{wf.workflow_id}' is marked '{status_upper}' but its consolidated_report payload is missing."
        )
    schema_model = ConsolidatedResearchReportSchema.model_validate(wf.consolidated_report)
    rep = wf.consolidated_report
    if not (rep.get("executive_summary") or {}).get("narrative"):
        raise ReportPayloadError(f"Workflow '{wf.workflow_id}' consolidated report lacks an executive summary narrative.")
    if not (rep.get("company_and_context") or {}).get("ticker"):
        raise ReportPayloadError(f"Workflow '{wf.workflow_id}' consolidated report lacks company_and_context metadata.")
    return schema_model


def _sanitize_filename_token(raw: Optional[str], fallback: str = "REPORT") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "", str(raw or "").strip())
    return cleaned[:48] if cleaned else fallback


def _extract_generation_date(wf: models.WorkflowExecution, report: Dict[str, Any]) -> str:
    candidates = [
        getattr(wf, "report_generated_at", None),
        (report.get("company_and_context") or {}).get("report_generated_at"),
        getattr(wf, "completed_at", None),
        getattr(wf, "created_at", None),
    ]
    for cand in candidates:
        if isinstance(cand, datetime.datetime):
            return cand.date().isoformat()
        if isinstance(cand, str) and len(cand) >= 10:
            try:
                return datetime.datetime.fromisoformat(cand.replace("Z", "+00:00")).date().isoformat()
            except Exception:
                if re.match(r"^\d{4}-\d{2}-\d{2}", cand):
                    return cand[:10]
    return "undated"


def build_pdf_filename(
    wf: models.WorkflowExecution,
    stock: Optional[models.Stock],
    report: Dict[str, Any],
) -> str:
    ticker = _sanitize_filename_token(
        (stock.ticker if stock else None) or (report.get("company_and_context") or {}).get("ticker"),
        fallback="EQUITY",
    ).upper()
    gen_date = _extract_generation_date(wf, report)
    wf_tok = _sanitize_filename_token(wf.workflow_id, fallback="workflow")
    return f"EquityLens_{ticker}_{gen_date}_{wf_tok}.pdf"


def _fmt_text(value: Any, default: str = "Not Available") -> str:
    if value is None or value == "":
        return default
    txt = str(value).replace("\xa0", " ")
    # Strip non-BMP characters (e.g., emojis in scraped RSS headlines) unsupported by standard TTF fonts
    txt = "".join(ch for ch in txt if ord(ch) <= 0xFFFF)
    txt = " ".join(txt.split())
    if not _SUPPORTS_RUPEE:
        txt = txt.replace("\u20b9", "INR ")
    return escape(txt)


def _fmt_dt_display(value: Any) -> str:
    if not value:
        return "Not Available"
    if isinstance(value, datetime.datetime):
        return value.strftime("%d %b %Y, %H:%M UTC")
    try:
        dt = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.strftime("%d %b %Y, %H:%M UTC")
    except Exception:
        return str(value)


def _fmt_metric_cell(v: Any) -> str:
    if isinstance(v, dict):
        if v.get("formatted") is not None:
            return str(v["formatted"])
        if v.get("value") is not None:
            return str(v["value"])
        if v.get("unavailable_reason"):
            return f"Unavailable ({v['unavailable_reason']})"
        return "Not Available"
    if v is None:
        return "Not Available"
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def _statement_items_to_paragraphs(items: Any, body_style: ParagraphStyle, muted_style: ParagraphStyle) -> List[Any]:
    flow: List[Any] = []
    for item in (items or []):
        if isinstance(item, dict) and "text" in item:
            eids = ", ".join(str(e) for e in (item.get("evidence_ids") or []))
            txt_html = f"&bull;&nbsp;{_fmt_text(item.get('text'))}"
            if eids:
                txt_html += f' <font color="#64748B" size="8">[Evidence: {_fmt_text(eids)}]</font>'
            flow.append(Paragraph(txt_html, body_style))
        else:
            flow.append(Paragraph(f"&bull;&nbsp;{_fmt_text(item)}", body_style))
    if not flow:
        flow.append(Paragraph("None recorded for this report version.", muted_style))
    return flow


def generate_research_report_pdf(
    wf: models.WorkflowExecution,
    stock: Optional[models.Stock] = None,
) -> Tuple[bytes, str]:
    """
    Validates the stored consolidated_report JSONB payload and generates an institutional
    PDF document with embedded Unicode fonts supporting Indian Rupee symbols.
    Returns (pdf_bytes, sanitized_filename).
    """
    _ensure_pdf_fonts()
    validate_stored_consolidated_report(wf)

    rep: Dict[str, Any] = dict(wf.consolidated_report or {})
    ctx = rep.get("company_and_context") or {}
    es = rep.get("executive_summary") or {}
    fa = rep.get("fundamental_analysis") or {}
    ta = rep.get("technical_analysis") or {}
    ns = rep.get("news_and_sentiment_analysis") or {}
    ra = rep.get("risk_assessment") or {}
    ca = rep.get("cross_agent_findings") or {}
    rc = rep.get("research_conclusion") or {}
    ev = rep.get("evidence_and_limitations") or {}
    meth = ev.get("methodology_versions") or wf.methodology_versions or {}

    filename = build_pdf_filename(wf, stock, rep)
    company_name = ctx.get("company_name") or (stock.name if stock else "Equity Security")
    ticker = ctx.get("ticker") or (stock.ticker if stock else "")
    exchange = ctx.get("exchange") or (stock.exchange if stock else "NSE")
    period = str(ctx.get("analysis_period") or wf.analysis_period or "1y").upper()
    price_val = ctx.get("latest_market_price")
    price_str = f"₹{float(price_val):,.2f}" if price_val is not None else "Not Available"
    if not _SUPPORTS_RUPEE:
        price_str = price_str.replace("₹", "INR ")
    price_date = ctx.get("latest_price_date") or "Not Available"
    gen_display = _fmt_dt_display(
        getattr(wf, "report_generated_at", None) or ctx.get("report_generated_at") or wf.completed_at
    )
    sup_version = meth.get("SUPERVISOR") or "legacy"

    styles = getSampleStyleSheet()
    s_brand = ParagraphStyle("EqBrand", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=9.5, textColor=colors.HexColor("#CBD5E1"))
    s_title = ParagraphStyle("EqTitle", parent=styles["Title"], fontName=_FONT_BOLD, fontSize=17, leading=21, textColor=colors.white, alignment=TA_LEFT, spaceAfter=3)
    s_sub = ParagraphStyle("EqSub", parent=styles["Normal"], fontName=_FONT_REG, fontSize=9.5, leading=13, textColor=colors.HexColor("#E2E8F0"))
    s_h2 = ParagraphStyle("EqH2", parent=styles["Heading2"], fontName=_FONT_BOLD, fontSize=12, leading=16, textColor=NAVY, spaceBefore=10, spaceAfter=5)
    s_h3 = ParagraphStyle("EqH3", parent=styles["Heading3"], fontName=_FONT_BOLD, fontSize=10, leading=14, textColor=BLUE, spaceBefore=6, spaceAfter=3)
    s_body = ParagraphStyle("EqBody", parent=styles["Normal"], fontName=_FONT_REG, fontSize=9.2, leading=13.5, textColor=TEXT_MAIN, spaceAfter=4)
    s_muted = ParagraphStyle("EqMuted", parent=styles["Normal"], fontName=_FONT_ITAL, fontSize=8.5, leading=12, textColor=TEXT_MUTED, spaceAfter=3)
    s_tbl_hdr = ParagraphStyle("EqTblHdr", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=8.4, leading=11, textColor=colors.white)
    s_tbl_cell = ParagraphStyle("EqTblCell", parent=styles["Normal"], fontName=_FONT_REG, fontSize=8.4, leading=11.5, textColor=TEXT_MAIN)
    s_tbl_bold = ParagraphStyle("EqTblBold", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=8.4, leading=11.5, textColor=TEXT_MAIN)
    s_warn = ParagraphStyle("EqWarn", parent=styles["Normal"], fontName=_FONT_BOLD, fontSize=8.8, leading=12.5, textColor=WARN_FG)
    s_disclaimer = ParagraphStyle("EqDisc", parent=styles["Normal"], fontName=_FONT_ITAL, fontSize=8.2, leading=11.5, textColor=TEXT_MUTED)

    buf = io.BytesIO()
    usable_width = A4[0] - 28 * mm

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"EquityLens Research Report - {ticker}",
        author="EquityLens Financial Intelligence Platform",
    )

    def _draw_chrome(canvas, doc_obj):
        canvas.saveState()
        # Subtle running footer + top accent rule on subsequent pages
        page_num = canvas.getPageNumber()
        if page_num > 1:
            canvas.setStrokeColor(BORDER)
            canvas.setLineWidth(0.6)
            canvas.line(14 * mm, A4[1] - 12 * mm, A4[0] - 14 * mm, A4[1] - 12 * mm)
            canvas.setFont(_FONT_BOLD, 8)
            canvas.setFillColor(NAVY)
            canvas.drawString(14 * mm, A4[1] - 10 * mm, f"EquityLens | {company_name} ({exchange}: {ticker})")
            canvas.setFont(_FONT_REG, 8)
            canvas.setFillColor(TEXT_MUTED)
            canvas.drawRightString(A4[0] - 14 * mm, A4[1] - 10 * mm, f"Workflow: {wf.workflow_id} | Period: {period}")

        canvas.setStrokeColor(BORDER)
        canvas.setLineWidth(0.6)
        canvas.line(14 * mm, 12 * mm, A4[0] - 14 * mm, 12 * mm)
        canvas.setFont(_FONT_REG, 7.8)
        canvas.setFillColor(TEXT_MUTED)
        canvas.drawString(14 * mm, 8.2 * mm, "EquityLens Financial Intelligence Platform • Informational Equity Research Only (No Investment Advice)")
        canvas.drawRightString(A4[0] - 14 * mm, 8.2 * mm, f"Page {page_num}")
        canvas.restoreState()

    story: List[Any] = []

    # --- REPORT COVER / HEADER BLOCK ---
    header_tbl = Table(
        [
            [Paragraph("EQUITYLENS FINANCIAL INTELLIGENCE", s_brand)],
            [Paragraph(f"Multi-Agent Financial Research Report &mdash; {_fmt_text(company_name)}", s_title)],
            [Paragraph(f"{_fmt_text(exchange)}: {_fmt_text(ticker)} &nbsp;|&nbsp; Sector: {_fmt_text(ctx.get('sector'))} &nbsp;|&nbsp; Analysis Period: {_fmt_text(period)}", s_sub)],
        ],
        colWidths=[usable_width],
    )
    header_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 11),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    story.append(header_tbl)
    story.append(Spacer(1, 5))

    mode_raw = str(es.get("analysis_mode") or "DETERMINISTIC_SUPERVISOR_SYNTHESIS")
    mode_label = "Gemini AI Synthesis" if "GEMINI" in mode_raw.upper() else "Deterministic Synthesis"
    meta_grid = Table(
        [
            [
                Paragraph("<b>Report Generated</b>", s_tbl_cell),
                Paragraph(_fmt_text(gen_display), s_tbl_cell),
                Paragraph("<b>Latest Recorded Price</b>", s_tbl_cell),
                Paragraph(_fmt_text(f"{price_str} ({price_date})"), s_tbl_bold),
            ],
            [
                Paragraph("<b>Workflow ID</b>", s_tbl_cell),
                Paragraph(_fmt_text(wf.workflow_id), s_tbl_cell),
                Paragraph("<b>Status / Mode</b>", s_tbl_cell),
                Paragraph(_fmt_text(f"{wf.execution_status} ({mode_label})"), s_tbl_cell),
            ],
            [
                Paragraph("<b>Schema / Supervisor</b>", s_tbl_cell),
                Paragraph(_fmt_text(f"v{rep.get('report_schema_version', '1.0')} / {sup_version}"), s_tbl_cell),
                Paragraph("<b>Snapshot ID</b>", s_tbl_cell),
                Paragraph(_fmt_text(str(ctx.get("workflow_input_snapshot_id") or "N/A")[:24]), s_tbl_cell),
            ],
        ],
        colWidths=[usable_width * 0.19, usable_width * 0.31, usable_width * 0.21, usable_width * 0.29],
    )
    meta_grid.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BG_LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_grid)

    if str(wf.execution_status or "").upper() == "PARTIAL":
        story.append(Spacer(1, 6))
        warn_box = Table(
            [[Paragraph("<b>PARTIAL REPORT NOTICE:</b> One or more specialist analytical modules experienced incomplete data or partial execution. Verify Coverage &amp; Limitations below before relying on individual sections.", s_warn)]],
            colWidths=[usable_width],
        )
        warn_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), WARN_BG),
            ("BOX", (0, 0), (-1, -1), 0.8, WARN_FG),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(warn_box)

    # --- 1. EXECUTIVE SUMMARY & CLASSIFICATION OVERVIEW ---
    story.append(Paragraph("1. Consolidated Executive Summary", s_h2))
    story.append(Paragraph(_fmt_text(es.get("narrative")), s_body))
    if es.get("integrated_interpretation"):
        story.append(Paragraph("Cross-Horizon Synthesis", s_h3))
        story.append(Paragraph(_fmt_text(es.get("integrated_interpretation")), s_body))

    cls_tbl = Table(
        [
            [
                Paragraph("Analytical Lens", s_tbl_hdr),
                Paragraph("Classification", s_tbl_hdr),
                Paragraph("Score / Metric", s_tbl_hdr),
                Paragraph("Scope / Observations", s_tbl_hdr),
            ],
            [
                Paragraph("Fundamental Analysis", s_tbl_bold),
                Paragraph(_fmt_text(fa.get("verdict")), s_tbl_bold),
                Paragraph(_fmt_text(f"{fa.get('score_100')}/100" if fa.get("score_100") is not None else "N/A"), s_tbl_cell),
                Paragraph(_fmt_text(f"Period: {fa.get('reporting_period', 'N/A')} | Status: {fa.get('execution_status', 'N/A')}"), s_tbl_cell),
            ],
            [
                Paragraph("Technical Analysis", s_tbl_bold),
                Paragraph(_fmt_text(ta.get("bias")), s_tbl_bold),
                Paragraph(_fmt_text(f"RSI-14: {(ta.get('indicators') or {}).get('rsi_14', 'N/A')}"), s_tbl_cell),
                Paragraph(_fmt_text(f"{ta.get('records_analyzed', 0)} sessions ({ta.get('price_basis', 'Adjusted Close')})"), s_tbl_cell),
            ],
            [
                Paragraph("News &amp; Sentiment", s_tbl_bold),
                Paragraph(_fmt_text(ns.get("overall_sentiment")), s_tbl_bold),
                Paragraph(_fmt_text(f"Score: {ns.get('sentiment_score') if ns.get('sentiment_score') is not None else 'N/A'}"), s_tbl_cell),
                Paragraph(_fmt_text(f"Analyzed: {(ns.get('metrics') or {}).get('analyzed_articles_count', 0)} articles (90d window)"), s_tbl_cell),
            ],
            [
                Paragraph("Quantitative Risk", s_tbl_bold),
                Paragraph(_fmt_text(ra.get("risk_level")), s_tbl_bold),
                Paragraph(_fmt_text(f"Risk Score: {ra.get('risk_score')}/100" if ra.get("risk_score") is not None else "N/A"), s_tbl_cell),
                Paragraph(_fmt_text(f"20d Vol: {(ra.get('quantitative_metrics') or {}).get('volatility_20d_pct', 'N/A')}% | MaxDD: {(ra.get('quantitative_metrics') or {}).get('max_drawdown_pct', 'N/A')}%"), s_tbl_cell),
            ],
        ],
        colWidths=[usable_width * 0.22, usable_width * 0.18, usable_width * 0.20, usable_width * 0.40],
        repeatRows=1,
    )
    cls_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BLUE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(Spacer(1, 4))
    story.append(cls_tbl)

    # --- 2. FUNDAMENTAL ANALYSIS ---
    fund_section: List[Any] = [
        Paragraph(f"2. Fundamental Analysis ({_fmt_text(fa.get('verdict'))})", s_h2),
        Paragraph(
            f"<b>Reporting Period:</b> {_fmt_text(fa.get('reporting_period'))} &nbsp;|&nbsp; "
            f"<b>Deterministic Verdict Score:</b> {_fmt_text(fa.get('score_100'))}/100 &nbsp;|&nbsp; "
            f"<b>Status:</b> {_fmt_text(fa.get('execution_status'))}",
            s_body,
        ),
    ]
    if fa.get("ai_summary"):
        fund_section.append(Paragraph(_fmt_text(fa.get("ai_summary")), s_body))
    f_ratios = fa.get("key_ratios") or {}
    ratio_rows = [[Paragraph("Financial Metric", s_tbl_hdr), Paragraph("Computed Value", s_tbl_hdr), Paragraph("Notes / Scope", s_tbl_hdr)]]
    for mk, mv in f_ratios.items():
        if isinstance(mv, dict):
            note_bits = []
            if mv.get("period_end"):
                note_bits.append(f"Period: {mv['period_end']}")
            if mv.get("is_provisional"):
                note_bits.append("Provisional/Excluded")
            if mv.get("uses_older_bvps_fallback"):
                note_bits.append("Prior BVPS fallback")
            if mv.get("unavailable_reason"):
                note_bits.append(str(mv["unavailable_reason"]))
            note_txt = "; ".join(note_bits) or "Authoritative verified input"
        else:
            note_txt = "Computed ratio"
        ratio_rows.append([
            Paragraph(_fmt_text(mk.replace("_", " ").title()), s_tbl_bold),
            Paragraph(_fmt_text(_fmt_metric_cell(mv)), s_tbl_cell),
            Paragraph(_fmt_text(note_txt), s_tbl_cell),
        ])
    if len(ratio_rows) > 1:
        f_tbl = Table(ratio_rows, colWidths=[usable_width * 0.28, usable_width * 0.22, usable_width * 0.50], repeatRows=1)
        f_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        fund_section.append(f_tbl)
    story.append(KeepTogether(fund_section[:3]))
    if len(fund_section) > 3:
        story.append(fund_section[3])

    # --- 3. TECHNICAL ANALYSIS ---
    tech_section: List[Any] = [
        Paragraph(f"3. Technical Analysis ({_fmt_text(ta.get('bias'))})", s_h2),
        Paragraph(
            f"<b>Price Basis:</b> {_fmt_text(ta.get('price_basis'))} &nbsp;|&nbsp; "
            f"<b>Sessions Analyzed:</b> {_fmt_text(ta.get('records_analyzed'))} &nbsp;|&nbsp; "
            f"<b>Status:</b> {_fmt_text(ta.get('execution_status'))}",
            s_body,
        ),
    ]
    if ta.get("ai_summary"):
        tech_section.append(Paragraph(_fmt_text(ta.get("ai_summary")), s_body))
    t_ind = ta.get("indicators") or {}
    ind_items = [(k, v) for k, v in t_ind.items() if v is not None]
    if ind_items:
        t_rows = [[Paragraph("Technical Indicator", s_tbl_hdr), Paragraph("Value", s_tbl_hdr), Paragraph("Technical Indicator", s_tbl_hdr), Paragraph("Value", s_tbl_hdr)]]
        for i in range(0, len(ind_items), 2):
            k1, v1 = ind_items[i]
            k2, v2 = ind_items[i + 1] if i + 1 < len(ind_items) else ("", "")
            t_rows.append([
                Paragraph(_fmt_text(k1.replace("_", " ").upper()), s_tbl_bold),
                Paragraph(_fmt_text(_fmt_metric_cell(v1)), s_tbl_cell),
                Paragraph(_fmt_text(k2.replace("_", " ").upper()) if k2 else "", s_tbl_bold),
                Paragraph(_fmt_text(_fmt_metric_cell(v2)) if k2 else "", s_tbl_cell),
            ])
        t_tbl = Table(t_rows, colWidths=[usable_width * 0.27, usable_width * 0.23, usable_width * 0.27, usable_width * 0.23], repeatRows=1)
        t_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        tech_section.append(t_tbl)
    story.append(KeepTogether(tech_section))

    # --- 4. NEWS & SENTIMENT ANALYSIS ---
    news_section: List[Any] = [
        Paragraph(f"4. News &amp; Sentiment Analysis ({_fmt_text(ns.get('overall_sentiment'))})", s_h2),
        Paragraph(
            f"<b>Composite Sentiment Score:</b> {_fmt_text(ns.get('sentiment_score'))} &nbsp;|&nbsp; "
            f"<b>Articles Analyzed:</b> {_fmt_text((ns.get('metrics') or {}).get('analyzed_articles_count', 0))} &nbsp;|&nbsp; "
            f"<b>Status:</b> {_fmt_text(ns.get('execution_status'))}",
            s_body,
        ),
    ]
    if ns.get("ai_summary"):
        news_section.append(Paragraph(_fmt_text(ns.get("ai_summary")), s_body))
    events = ns.get("key_corporate_events") or []
    if events:
        news_section.append(Paragraph("Key Corporate Headline Themes", s_h3))
        for ev_item in events[:6]:
            if isinstance(ev_item, dict):
                ev_title = ev_item.get("title") or ev_item.get("headline") or ev_item.get("summary") or ""
                ev_cat = ev_item.get("category") or "GENERAL"
                ev_sent = ev_item.get("sentiment") or "NEUTRAL"
                ev_imp = ev_item.get("impact")
                tag = f"{ev_cat} | {ev_sent}" + (f" | {ev_imp} Impact" if ev_imp else "")
                news_section.append(Paragraph(f"&bull;&nbsp;<b>[{_fmt_text(tag)}]</b> {_fmt_text(ev_title)}", s_body))
            else:
                news_section.append(Paragraph(f"&bull;&nbsp;{_fmt_text(ev_item)}", s_body))
    story.append(KeepTogether(news_section))

    # --- 5. RISK ASSESSMENT ---
    risk_section: List[Any] = [
        Paragraph(f"5. Quantitative Risk Assessment ({_fmt_text(ra.get('risk_level'))})", s_h2),
        Paragraph(
            f"<b>Composite Risk Score:</b> {_fmt_text(ra.get('risk_score'))}/100 &nbsp;|&nbsp; "
            f"<b>Classification:</b> {_fmt_text(ra.get('overall_recommendation') or ra.get('risk_level'))} &nbsp;|&nbsp; "
            f"<b>Status:</b> {_fmt_text(ra.get('execution_status'))}",
            s_body,
        ),
    ]
    if ra.get("ai_summary"):
        risk_section.append(Paragraph(_fmt_text(ra.get("ai_summary")), s_body))
    r_m = ra.get("quantitative_metrics") or {}
    _prose_risk_keys = {
        "var_method_disclosure",
        "risk_score_disclosure",
        "coverage_52w_note",
        "annualized_volatility_label",
    }
    r_rows = [[Paragraph("Risk Metric", s_tbl_hdr), Paragraph("Observed Value", s_tbl_hdr)]]
    for rk, rv in r_m.items():
        if rv is not None and rk not in _prose_risk_keys:
            r_rows.append([Paragraph(_fmt_text(rk.replace("_", " ").title()), s_tbl_bold), Paragraph(_fmt_text(_fmt_metric_cell(rv)), s_tbl_cell)])
    if len(r_rows) > 1:
        r_tbl = Table(r_rows, colWidths=[usable_width * 0.45, usable_width * 0.55], repeatRows=1)
        r_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        risk_section.append(r_tbl)
    for rlim in (ra.get("limitations") or [])[:3]:
        risk_section.append(Paragraph(f"<i>Note:</i> {_fmt_text(rlim)}", s_muted))
    story.append(KeepTogether(risk_section))

    # --- 6. CROSS-AGENT FINDINGS & DIVERGENCE ANALYSIS ---
    conflicts = ca.get("conflicts") or []
    div_section: List[Any] = [
        Paragraph(f"6. Cross-Agent Findings ({len(conflicts)} Divergence{'s' if len(conflicts) != 1 else ''} Detected)", s_h2),
        Paragraph(_fmt_text(ca.get("divergence_explanation")), s_body),
    ]
    if conflicts:
        c_rows = [[Paragraph("Conflict / Tension", s_tbl_hdr), Paragraph("Agents", s_tbl_hdr), Paragraph("Severity", s_tbl_hdr), Paragraph("Analytical Explanation", s_tbl_hdr)]]
        for c in conflicts:
            c_rows.append([
                Paragraph(_fmt_text(str(c.get("conflict_type") or "").replace("_", " ")), s_tbl_bold),
                Paragraph(_fmt_text(" vs ".join(c.get("participating_agents") or [])), s_tbl_cell),
                Paragraph(_fmt_text(c.get("significance")), s_tbl_cell),
                Paragraph(_fmt_text(c.get("explanation")), s_tbl_cell),
            ])
        c_tbl = Table(c_rows, colWidths=[usable_width * 0.22, usable_width * 0.16, usable_width * 0.11, usable_width * 0.51], repeatRows=1)
        c_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BLUE),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WARN_BG, colors.white]),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        div_section.append(c_tbl)
    story.append(KeepTogether(div_section))

    # --- 7. RESEARCH CONCLUSION ---
    story.append(Paragraph("7. Research Conclusion &amp; Analytical Considerations", s_h2))
    story.append(Paragraph(_fmt_text(rc.get("narrative")), s_body))
    if sup_version == "sup-v1-m3":
        story.append(Paragraph("<i>Compatibility Note: Exported from a legacy sup-v1-m3 snapshot; statement-level evidence ID tags were introduced in sup-v2-grounded. Original historical findings are preserved verbatim.</i>", s_muted))

    story.append(Paragraph("Key Strengths", s_h3))
    story.extend(_statement_items_to_paragraphs(rc.get("key_strengths"), s_body, s_muted))
    story.append(Paragraph("Key Concerns", s_h3))
    story.extend(_statement_items_to_paragraphs(rc.get("key_concerns"), s_body, s_muted))
    story.append(Paragraph("Uncertainties &amp; Monitoring Considerations", s_h3))
    story.extend(_statement_items_to_paragraphs(rc.get("uncertainties_and_monitoring"), s_body, s_muted))

    # --- 8. SOURCES, TRANSPARENCY & DISCLOSURES ---
    story.append(Paragraph("8. Sources, Transparency &amp; Methodological Disclosures", s_h2))

    src_trans = ev.get("source_transparency") or {}
    refs = ev.get("source_references") or []
    has_synthetic_evidence = bool(src_trans.get("is_synthetic_demo")) or any(
        is_synthetic_source(r) for r in refs
    ) or any(
        is_synthetic_source(d.get("title")) for d in ((src_trans.get("documents") or {}).get("items") or [])
    ) or any(
        is_synthetic_source(n.get("source_name")) for n in ((src_trans.get("news_articles_analyzed") or {}).get("items") or [])
    ) or is_synthetic_source((((src_trans.get("financial_data_used") or {}).get("market_prices") or {}).get("source")))
    if has_synthetic_evidence:
        syn_msg = src_trans.get("synthetic_data_disclosure") or (
            "Synthetic Demonstration Data Notice: This report uses clearly labelled synthetic demonstration fixtures "
            "(synthetic_demo_fixture / [Synthetic Demo]) with external market, news, and filing collectors disabled."
        )
        syn_box = Table([[Paragraph(f"<b>SYNTHETIC DEMONSTRATION DATA:</b> {_fmt_text(syn_msg)}", s_warn)]], colWidths=[usable_width])
        syn_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), WARN_BG),
            ("BOX", (0, 0), (-1, -1), 0.7, WARN_FG),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ]))
        story.append(syn_box)
        story.append(Spacer(1, 5))

    if src_trans:
        docs_st = src_trans.get("documents") or {}
        fin_st = src_trans.get("financial_data_used") or {}
        mkt_st = fin_st.get("market_prices") or {}
        news_st = src_trans.get("news_articles_analyzed") or {}
        mkt_src_lbl = mkt_st.get("source") or "Not recorded"
        st_rows = [
            [Paragraph("Source Category", s_tbl_hdr), Paragraph("Verified Snapshot Accounting", s_tbl_hdr)],
            [
                Paragraph("Corporate Filings &amp; URLs", s_tbl_bold),
                Paragraph(
                    _fmt_text(
                        f"Stored refs: {docs_st.get('stored_count', 0)} | Retrieved status: {docs_st.get('retrieved_status_count', 0)} | "
                        f"Substantively extracted PDFs: {docs_st.get('substantively_extracted_count', 0)} | "
                        f"Metadata-only placeholders: {docs_st.get('metadata_placeholder_count', 0)}"
                    ),
                    s_tbl_cell,
                ),
            ],
            [
                Paragraph("Financial Metrics &amp; EOD Prices", s_tbl_bold),
                Paragraph(
                    _fmt_text(
                        f"Metric rows: {fin_st.get('metrics_row_count', 0)} | EOD sessions: {mkt_st.get('sliced_prices_count', 0)} "
                        f"({mkt_st.get('earliest_date', 'N/A')} to {mkt_st.get('latest_date', 'N/A')}) | Price source: {mkt_src_lbl}"
                    ),
                    s_tbl_cell,
                ),
            ],
            [
                Paragraph("News Articles Funnel", s_tbl_bold),
                Paragraph(
                    _fmt_text(
                        f"Raw collected: {news_st.get('raw_collected', 0)} | Unique: {news_st.get('unique_collected', 0)} | "
                        f"Eligible recent (90d): {news_st.get('eligible_recent', 0)} | Analyzed: {news_st.get('analyzed_count', 0)}"
                    ),
                    s_tbl_cell,
                ),
            ],
        ]
        st_tbl = Table(st_rows, colWidths=[usable_width * 0.30, usable_width * 0.70], repeatRows=1)
        st_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_LIGHT]),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(st_tbl)
        story.append(Spacer(1, 5))
    else:
        story.append(Paragraph("<i>Source Transparency: Detailed document extraction accounting breakdown was not recorded in this legacy report version.</i>", s_muted))

    if refs:
        story.append(Paragraph("Evidence References", s_h3))
        for r in refs[:12]:
            story.append(Paragraph(f"&bull;&nbsp;{_fmt_text(r)}", s_body))

    prov_notes = ev.get("provisional_or_missing_disclosures") or []
    fb_notes = ev.get("ai_fallback_disclosures") or []
    lim_notes = ev.get("methodological_limitations") or []
    if prov_notes or fb_notes or lim_notes:
        story.append(Paragraph("Provisional Metrics, Limitations &amp; Fallback Disclosures", s_h3))
        for p in prov_notes:
            story.append(Paragraph(f"&bull;&nbsp;{_fmt_text(p)}", s_body))
        for fb in fb_notes:
            story.append(Paragraph(f"&bull;&nbsp;{_fmt_text(fb)}", s_body))
        for lm in lim_notes[:8]:
            story.append(Paragraph(f"&bull;&nbsp;{_fmt_text(lm)}", s_muted))

    meth_txt = ", ".join(f"{k}={v}" for k, v in sorted(meth.items()))
    story.append(Paragraph(f"<b>Methodology Versions:</b> {_fmt_text(meth_txt or 'Not recorded')} &nbsp;|&nbsp; <b>Schema Version:</b> v{_fmt_text(rep.get('report_schema_version', '1.0'))}", s_muted))
    story.append(Spacer(1, 4))
    disc_tbl = Table([[Paragraph(_fmt_text(rc.get("advisory_disclaimer") or "Informational financial research synthesis only. Not investment advice."), s_disclaimer)]], colWidths=[usable_width])
    disc_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BG_LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(disc_tbl)

    doc.build(story, onFirstPage=_draw_chrome, onLaterPages=_draw_chrome)
    return buf.getvalue(), filename
