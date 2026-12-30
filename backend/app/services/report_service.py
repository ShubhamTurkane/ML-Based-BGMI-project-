import logging
import math
from datetime import datetime
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.config import get_settings
from app.core.rules import MIN_MATCHES
from app.schemas.analysis import AnalysisResponse, AppError

logger = logging.getLogger(__name__)

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 18 * mm
BOTTOM_MARGIN = 22 * mm
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN
FOOTER_RULE_Y = 15 * mm
FOOTER_TEXT_Y = 10 * mm

REPORT_TITLE = "CheatCheck-BGMI Fair-Play Report"
DISCLAIMER = "Independent community analysis. Screenshot statistics cannot establish cheating."
ESTIMATE_NOTE = (
    "* Estimated from other stats. Reaction time and recoil control "
    "cannot be read from a stats screenshot."
)
NOT_AVAILABLE = "N/A"
MAX_FILENAME_CHARS = 90
MAX_TEXT_CHARS = 200
MAX_REASONS = 4

PROBABILITY_ROW_HEIGHT = 20.0
PROBABILITY_BAR_HEIGHT = 10.0
PROBABILITY_LABEL_WIDTH = 34 * mm
PROBABILITY_VALUE_WIDTH = 14 * mm
KD_CHART_HEIGHT = 150.0
KD_TICKS = 4

INK = HexColor("#1A1F2B")
MUTED = HexColor("#5A6270")
AMBER = HexColor("#F5B301")
RULE = HexColor("#D5D9E0")
TRACK = HexColor("#E6E9EE")
ROW_ALT = HexColor("#F4F6F9")
GREEN = HexColor("#2E7D32")
ORANGE = HexColor("#B45F06")
RED = HexColor("#C62828")

LEVEL_COLORS = {"cheat": RED, "suspicious": ORANGE, "clean": GREEN, "insufficient": ORANGE}

PROBABILITY_ROWS: list[tuple[str, str]] = [
    ("aimbot", "Aimbot"),
    ("recoil_script", "Recoil Script"),
    ("wallhack", "Wallhack"),
]


def _clean(value: Any) -> str:
    text = "" if value is None else str(value)
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    text = text.encode("latin-1", "replace").decode("latin-1")
    return " ".join(text.split())


def _safe(value: Any, limit: int = MAX_TEXT_CHARS) -> str:
    text = _clean(value)
    if len(text) > limit:
        text = text[: limit - 3].rstrip() + "..."
    return escape(text)


def _fmt_number(value: Any, digits: int = 1) -> str:
    if value is None or isinstance(value, bool):
        return NOT_AVAILABLE
    try:
        number = float(value)
    except (TypeError, ValueError):
        return NOT_AVAILABLE
    if not math.isfinite(number):
        return NOT_AVAILABLE
    text = f"{number:,.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _with_suffix(text: str, suffix: str) -> str:
    return text if text == NOT_AVAILABLE else f"{text}{suffix}"


def _with_unit(value: Any, unit: str) -> str:
    text = _fmt_number(value, 2)
    if text == NOT_AVAILABLE:
        return text
    return f"{text}{'' if unit == '%' else ' '}{unit}"


def _fraction_percent(value: Any) -> str:
    if value is None:
        return NOT_AVAILABLE
    try:
        number = float(value)
    except (TypeError, ValueError):
        return NOT_AVAILABLE
    if not math.isfinite(number):
        return NOT_AVAILABLE
    return f"{number * 100:.0f}%"


def _timestamp(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    return str(value)


def _clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def _build_styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle(
            "title", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=INK
        ),
        "subtitle": ParagraphStyle(
            "subtitle", fontName="Helvetica", fontSize=9, leading=12, textColor=MUTED
        ),
        "section": ParagraphStyle(
            "section",
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=INK,
            spaceBefore=12,
        ),
        "label": ParagraphStyle(
            "label", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=MUTED
        ),
        "value": ParagraphStyle(
            "value",
            fontName="Helvetica",
            fontSize=9,
            leading=11,
            textColor=INK,
            wordWrap="CJK",
        ),
        "cell": ParagraphStyle(
            "cell", fontName="Helvetica", fontSize=9, leading=11, textColor=INK
        ),
        "cell_bold": ParagraphStyle(
            "cell_bold", fontName="Helvetica-Bold", fontSize=9, leading=11, textColor=INK
        ),
        "head": ParagraphStyle(
            "head",
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=colors.white,
        ),
        "head_center": ParagraphStyle(
            "head_center",
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=colors.white,
            alignment=TA_CENTER,
        ),
        "stat_value": ParagraphStyle(
            "stat_value",
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=INK,
            alignment=TA_CENTER,
        ),
        "body": ParagraphStyle(
            "body", fontName="Helvetica", fontSize=10, leading=14, textColor=INK
        ),
        "bullet": ParagraphStyle(
            "bullet",
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=INK,
            leftIndent=12,
            bulletIndent=0,
            spaceAfter=3,
        ),
        "note": ParagraphStyle(
            "note",
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=10,
            textColor=MUTED,
            spaceBefore=4,
        ),
        "verdict_title": ParagraphStyle(
            "verdict_title",
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13,
            textColor=colors.white,
        ),
        "verdict_label": ParagraphStyle(
            "verdict_label",
            fontName="Helvetica-Bold",
            fontSize=24,
            leading=28,
            textColor=colors.white,
        ),
        "verdict_caption": ParagraphStyle(
            "verdict_caption",
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=colors.white,
            alignment=TA_RIGHT,
        ),
        "verdict_confidence": ParagraphStyle(
            "verdict_confidence",
            fontName="Helvetica-Bold",
            fontSize=24,
            leading=28,
            textColor=colors.white,
            alignment=TA_RIGHT,
        ),
    }


def _section(title: str, styles: dict[str, ParagraphStyle], content: list[Flowable]) -> KeepTogether:
    return KeepTogether(
        [
            Paragraph(_safe(title.upper()), styles["section"]),
            HRFlowable(width="100%", thickness=0.8, color=AMBER, spaceBefore=2, spaceAfter=6),
            *content,
        ]
    )


def _header(analysis: AnalysisResponse, styles: dict[str, ParagraphStyle]) -> list[Flowable]:
    subtitle = f"Analysis {_safe(analysis.analysis_id, 40)}  |  {_safe(_timestamp(analysis.created_at), 40)}"
    return [
        Paragraph(_safe(REPORT_TITLE), styles["title"]),
        Spacer(1, 3),
        Paragraph(subtitle, styles["subtitle"]),
        HRFlowable(width="100%", thickness=2, color=AMBER, spaceBefore=6, spaceAfter=8),
    ]


def _meta_table(analysis: AnalysisResponse, styles: dict[str, ParagraphStyle]) -> Table:
    meta = analysis.meta
    perspective = meta.perspective
    if meta.game_mode == "Ultimate Royale (Ranked)":
        perspective = perspective.removeprefix("Classic (").removesuffix(")")
    source = {"trained": "Synthetic training data", "rule": "Community rule"}.get(meta.model_source, "Skipped")
    imputed = ", ".join(meta.imputed_fields) if meta.imputed_fields else "None"
    pairs: list[tuple[str, str, str, str]] = [
        ("Analysis ID", analysis.analysis_id, "Created (UTC)", _timestamp(analysis.created_at)),
        (
            "File",
            _clean(analysis.filename)[:MAX_FILENAME_CHARS],
            "Scan time",
            _with_suffix(_fmt_number(analysis.scan_time_seconds, 1), " s"),
        ),
        ("Game mode", meta.game_mode, "Region", meta.region),
        ("Perspective", perspective, "Model", source),
        (
            "Stats source" if meta.reviewed else "OCR confidence",
            "Manually reviewed" if meta.reviewed else _fraction_percent(meta.ocr_mean_confidence),
            "Low sample",
            "Yes" if meta.low_sample else "No",
        ),
    ]
    rows: list[list[Paragraph | str]] = []
    for left_label, left_value, right_label, right_value in pairs:
        rows.append(
            [
                Paragraph(_safe(left_label), styles["label"]),
                Paragraph(_safe(left_value, MAX_FILENAME_CHARS), styles["value"]),
                Paragraph(_safe(right_label), styles["label"]),
                Paragraph(_safe(right_value, MAX_FILENAME_CHARS), styles["value"]),
            ]
        )
    rows.append(
        [
            Paragraph("Imputed fields", styles["label"]),
            Paragraph(_safe(imputed), styles["value"]),
            "",
            "",
        ]
    )
    last = len(rows) - 1
    table = Table(
        rows,
        colWidths=[28 * mm, CONTENT_WIDTH / 2 - 28 * mm, 28 * mm, CONTENT_WIDTH / 2 - 28 * mm],
    )
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("SPAN", (1, last), (3, last)),
            ]
        )
    )
    return table


def _verdict_block(analysis: AnalysisResponse, styles: dict[str, ParagraphStyle]) -> Table:
    verdict = analysis.verdict
    color = LEVEL_COLORS.get(verdict.level, INK)
    if verdict.level == "insufficient":
        minimum = MIN_MATCHES
        left: list[Flowable] = [
            Paragraph("RESULT", styles["verdict_title"]),
            Paragraph(_safe(verdict.title), styles["verdict_label"]),
        ]
        right: list[Flowable] = [
            Paragraph("MATCHES NEEDED", styles["verdict_caption"]),
            Paragraph(f"{minimum}+", styles["verdict_confidence"]),
        ]
    elif verdict.confidence is None:
        left = [Paragraph(_safe(verdict.title), styles["verdict_label"])]
        right = [Paragraph("HARD RULE", styles["verdict_caption"])]
    else:
        left = [
            Paragraph(_safe(verdict.title), styles["verdict_title"]),
            Paragraph(_safe(verdict.label), styles["verdict_label"]),
        ]
        right = [
            Paragraph("MODEL SCORE", styles["verdict_caption"]),
            Paragraph(_with_suffix(_fmt_number(verdict.confidence, 0), "%"), styles["verdict_confidence"]),
        ]
    table = Table([[left, right]], colWidths=[CONTENT_WIDTH * 0.62, CONTENT_WIDTH * 0.38])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), color),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    return table


def _score_color(value: float) -> colors.Color:
    settings = get_settings()
    if value >= float(settings.cheat_threshold):
        return RED
    if value >= float(settings.suspicious_threshold):
        return ORANGE
    return GREEN


def _probability_drawing(probabilities: dict[str, Any], width: float) -> Drawing:
    height = PROBABILITY_ROW_HEIGHT * len(PROBABILITY_ROWS)
    track_x = PROBABILITY_LABEL_WIDTH
    track_width = width - PROBABILITY_LABEL_WIDTH - PROBABILITY_VALUE_WIDTH
    drawing = Drawing(width, height)
    for index, (key, label) in enumerate(PROBABILITY_ROWS):
        raw = probabilities.get(key, 0)
        try:
            number = float(raw)
        except (TypeError, ValueError):
            number = 0.0
        value = _clamp(number if math.isfinite(number) else 0.0, 0.0, 100.0)
        y = height - (index + 1) * PROBABILITY_ROW_HEIGHT + (
            PROBABILITY_ROW_HEIGHT - PROBABILITY_BAR_HEIGHT
        ) / 2
        drawing.add(
            String(0, y + 1.5, label, fontName="Helvetica", fontSize=9, fillColor=INK)
        )
        drawing.add(
            Rect(
                track_x,
                y,
                track_width,
                PROBABILITY_BAR_HEIGHT,
                fillColor=TRACK,
                strokeColor=None,
            )
        )
        if value > 0:
            drawing.add(
                Rect(
                    track_x,
                    y,
                    track_width * value / 100.0,
                    PROBABILITY_BAR_HEIGHT,
                    fillColor=_score_color(value),
                    strokeColor=None,
                )
            )
        drawing.add(
            String(
                width,
                y + 1.5,
                f"{value:.0f}%",
                fontName="Helvetica-Bold",
                fontSize=9,
                fillColor=INK,
                textAnchor="end",
            )
        )
    return drawing


def _stats_table(analysis: AnalysisResponse, styles: dict[str, ParagraphStyle]) -> Table:
    stats = analysis.stats
    columns: list[tuple[str, str]] = [
        ("Matches", _fmt_number(stats.matches, 0)),
        (f"{analysis.meta.ratio_label} Ratio", _fmt_number(stats.kd_ratio, 2)),
        ("Headshot %", _with_suffix(_fmt_number(stats.headshot_pct, 2), "%")),
        ("Wins", _fmt_number(stats.wins, 0)),
        ("Top 10", _fmt_number(stats.top10, 0)),
        ("Damage", _fmt_number(stats.damage, 1)),
        ("Accuracy", _with_suffix(_fmt_number(stats.accuracy_pct, 2), "%")),
        ("Avg assists", _fmt_number(stats.avg_assists, 2)),
        ("Most finishes", _fmt_number(stats.most_finishes, 0)),
    ]
    header = [Paragraph(_safe(name), styles["head_center"]) for name, _ in columns]
    values = [Paragraph(_safe(text), styles["stat_value"]) for _, text in columns]
    table = Table([header, values], colWidths=[CONTENT_WIDTH / len(columns)] * len(columns))
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), INK),
                ("BACKGROUND", (0, 1), (-1, 1), ROW_ALT),
                ("GRID", (0, 0), (-1, -1), 0.4, RULE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _comparison_table(
    analysis: AnalysisResponse, styles: dict[str, ParagraphStyle]
) -> tuple[Table | None, bool]:
    if not analysis.comparison:
        return None, False
    rows: list[list[Paragraph]] = [
        [
            Paragraph("Metric", styles["head"]),
            Paragraph("Player", styles["head"]),
            Paragraph("Model baseline", styles["head"]),
            Paragraph("Source", styles["head"]),
        ]
    ]
    any_estimated = False
    for item in analysis.comparison:
        estimated = bool(item.estimated)
        any_estimated = any_estimated or estimated
        player = _with_unit(item.value, item.unit)
        if estimated:
            player = f"{player} *"
        rows.append(
            [
                Paragraph(_safe(item.label), styles["cell_bold"]),
                Paragraph(_safe(player), styles["cell"]),
                Paragraph(_safe(_with_unit(item.normal, item.unit)), styles["cell"]),
                Paragraph("Estimated *" if estimated else "Player stats", styles["cell"]),
            ]
        )
    table = Table(rows, colWidths=[60 * mm, 38 * mm, 38 * mm, CONTENT_WIDTH - 136 * mm])
    commands: list[tuple[Any, ...]] = [
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("GRID", (0, 0), (-1, -1), 0.4, RULE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for index in range(2, len(rows), 2):
        commands.append(("BACKGROUND", (0, index), (-1, index), ROW_ALT))
    table.setStyle(TableStyle(commands))
    return table, any_estimated


def _reason_paragraphs(
    analysis: AnalysisResponse, styles: dict[str, ParagraphStyle]
) -> list[Flowable]:
    reasons = list(analysis.reasons)[:MAX_REASONS]
    if not reasons:
        return [Paragraph("No notable indicators were reported.", styles["body"])]
    return [
        Paragraph(_safe(reason.text), styles["bullet"], bulletText="\u2022")
        for reason in reasons
    ]


def _nice_ceiling(value: float) -> float:
    magnitude = 10 ** math.floor(math.log10(value))
    for factor in (1, 2, 2.5, 5, 10):
        if value <= factor * magnitude:
            return factor * magnitude
    return 10 * magnitude


def _kd_drawing(days: list[str], values: list[float], width: float) -> Drawing:
    left, right, top, bottom = 34.0, 10.0, 10.0, 22.0
    plot_width = width - left - right
    plot_height = KD_CHART_HEIGHT - top - bottom
    ceiling = _nice_ceiling(max(max(values), 1.0))
    drawing = Drawing(width, KD_CHART_HEIGHT)
    for tick in range(KD_TICKS + 1):
        y = bottom + plot_height * tick / KD_TICKS
        drawing.add(Line(left, y, left + plot_width, y, strokeColor=RULE, strokeWidth=0.5))
        drawing.add(
            String(
                left - 4,
                y - 3,
                _fmt_number(ceiling * tick / KD_TICKS, 1),
                fontName="Helvetica",
                fontSize=7,
                fillColor=MUTED,
                textAnchor="end",
            )
        )
    step = plot_width / (len(values) - 1)
    points = [
        (left + index * step, bottom + plot_height * _clamp(value, 0.0, ceiling) / ceiling)
        for index, value in enumerate(values)
    ]
    drawing.add(
        PolyLine(
            [coordinate for point in points for coordinate in point],
            strokeColor=AMBER,
            strokeWidth=2,
        )
    )
    for index, (x, y) in enumerate(points):
        drawing.add(Circle(x, y, 2.5, fillColor=AMBER, strokeColor=INK, strokeWidth=0.5))
        drawing.add(
            String(
                x,
                bottom - 13,
                _clean(days[index])[:6],
                fontName="Helvetica",
                fontSize=7,
                fillColor=MUTED,
                textAnchor="middle",
            )
        )
    return drawing


def _kd_flowable(analysis: AnalysisResponse) -> Drawing | None:
    trend = analysis.kd_trend
    if not trend or len(trend) < 2:
        return None
    values: list[float] = []
    days: list[str] = []
    for point in trend:
        try:
            number = float(point.kd)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(number):
            return None
        values.append(number)
        days.append(str(point.day))
    return _kd_drawing(days, values, CONTENT_WIDTH)


def _build_story(analysis: AnalysisResponse, styles: dict[str, ParagraphStyle]) -> list[Flowable]:
    insufficient = analysis.verdict.level == "insufficient"
    story: list[Flowable] = []
    story.extend(_header(analysis, styles))
    story.append(_meta_table(analysis, styles))
    story.append(Spacer(1, 12))
    story.append(_verdict_block(analysis, styles))
    story.append(Paragraph(_safe(analysis.verdict.message), styles["note"]))
    if analysis.probabilities is not None:
        story.append(
            _section(
                "Model scores by category",
                styles,
                [_probability_drawing(analysis.probabilities.model_dump(), CONTENT_WIDTH)],
            )
        )
    stats_content = [_stats_table(analysis, styles)]
    if analysis.meta.ratio_label == "K/D":
        stats_content.append(Paragraph("F/D rules do not apply to K/D.", styles["note"]))
    story.append(_section("Player stats", styles, stats_content))
    if analysis.comparison:
        comparison, any_estimated = _comparison_table(analysis, styles)
        if comparison is not None:
            content: list[Flowable] = [comparison]
            if any_estimated:
                content.append(Paragraph(_safe(ESTIMATE_NOTE, 300), styles["note"]))
            story.append(_section("Model comparison", styles, content))
    story.append(_section("Why we think so", styles, _reason_paragraphs(analysis, styles)))
    if not insufficient:
        chart = _kd_flowable(analysis)
        if chart is not None:
            story.append(_section("K/D last 7 days", styles, [chart]))
    return story


def _draw_footer(canvas: Canvas, document: SimpleDocTemplate) -> None:
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, FOOTER_RULE_Y, PAGE_WIDTH - MARGIN, FOOTER_RULE_Y)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, FOOTER_TEXT_Y, DISCLAIMER)
    canvas.drawRightString(PAGE_WIDTH - MARGIN, FOOTER_TEXT_Y, f"Page {document.page}")
    canvas.restoreState()


def build_report_pdf(analysis: AnalysisResponse) -> bytes:
    try:
        styles = _build_styles()
        story = _build_story(analysis, styles)
        buffer = BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=MARGIN,
            rightMargin=MARGIN,
            topMargin=MARGIN,
            bottomMargin=BOTTOM_MARGIN,
            title=REPORT_TITLE,
            author="CheatCheck-BGMI",
            subject="Fair-play analysis report",
        )
        document.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
        return buffer.getvalue()
    except AppError:
        raise
    except Exception as error:
        logger.exception("PDF generation failed")
        raise AppError(
            code="internal_error",
            message="The report could not be generated.",
            status_code=500,
        ) from error
