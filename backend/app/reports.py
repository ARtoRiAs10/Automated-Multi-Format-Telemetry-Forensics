"""Incident & compliance PDF report generation (ReportLab, fully offline)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.graphics.shapes import Drawing, Line, PolyLine, String
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.processing.common import SEVERITY_ORDER

SEVERITY_COLORS = {
    "critical": colors.HexColor("#b91c1c"),
    "high": colors.HexColor("#ea580c"),
    "medium": colors.HexColor("#ca8a04"),
    "low": colors.HexColor("#2563eb"),
}


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("title", parent=base["Title"], fontSize=20, leading=24, spaceAfter=4),
        "subtitle": ParagraphStyle("subtitle", parent=base["Normal"], fontSize=9, textColor=colors.grey, alignment=TA_LEFT),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontSize=13, leading=16, spaceBefore=10, spaceAfter=4),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=10.5, leading=13, spaceBefore=6, spaceAfter=2),
        "body": ParagraphStyle("body", parent=base["Normal"], fontSize=8.5, leading=11.5),
        "small": ParagraphStyle("small", parent=base["Normal"], fontSize=7.5, leading=9.5, textColor=colors.HexColor("#374151")),
    }


def _chart(t, values, width=170 * mm, height=42 * mm, color="#1d4ed8", band=None, label=""):
    t = np.asarray(t, dtype=float)
    values = np.asarray(values, dtype=float)
    drawing = Drawing(width, height)
    left, right, top, bottom = 26, 6, 10, 16
    plot_w, plot_h = width - left - right, height - top - bottom
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        drawing.add(String(left, height / 2, "no data", fontName="Helvetica", fontSize=7))
        return drawing
    vmin, vmax = float(np.min(finite)), float(np.max(finite))
    if vmax - vmin < 1e-9:
        vmax = vmin + 1
    tmin, tmax = float(t[0]), float(t[-1])
    if tmax - tmin < 1e-9:
        tmax = tmin + 1

    def x_of(tv):
        return left + (tv - tmin) / (tmax - tmin) * plot_w

    def y_of(v):
        return bottom + (v - vmin) / (vmax - vmin) * plot_h

    for frac in (0, 0.25, 0.5, 0.75, 1.0):
        y = bottom + frac * plot_h
        drawing.add(Line(left, y, left + plot_w, y, strokeColor=colors.HexColor("#e5e7eb"), strokeWidth=0.4))
        drawing.add(String(2, y - 2, f"{vmin + frac * (vmax - vmin):.2f}", fontName="Helvetica", fontSize=5.5, fillColor=colors.grey))
    for frac in (0, 0.5, 1.0):
        x = left + frac * plot_w
        drawing.add(Line(x, bottom, x, bottom + plot_h, strokeColor=colors.HexColor("#f3f4f6"), strokeWidth=0.4))
        drawing.add(String(x - 8, 4, f"{tmin + frac * (tmax - tmin):.1f}s", fontName="Helvetica", fontSize=5.5, fillColor=colors.grey))
    if band:
        start, end = band
        for tv in np.linspace(max(start, tmin), min(end, tmax), 12):
            drawing.add(Line(x_of(tv), bottom, x_of(tv), bottom + plot_h, strokeColor=colors.HexColor("#fca5a5"), strokeWidth=0.5))
    points = [(x_of(tv), y_of(v)) for tv, v in zip(t, values) if np.isfinite(v)]
    if len(points) > 1:
        drawing.add(PolyLine(points, strokeColor=colors.HexColor(color), strokeWidth=1.1))
    drawing.add(String(left, height - 7, label, fontName="Helvetica-Bold", fontSize=6.5, fillColor=colors.HexColor("#111827")))
    return drawing


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.grey)
    canvas.drawString(18 * mm, 10 * mm, "UAV Fleet Flight-Debrief & Fault Diagnostics Platform - Confidential")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def generate_report(analysis: dict, log, out_path: str | Path, signoff: dict | None = None) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"Incident Report - {analysis['filename']}",
        author="UAV Fleet Diagnostics",
    )
    story = []
    story.append(Paragraph("UAV Flight Incident &amp; Compliance Report", styles["title"]))
    story.append(
        Paragraph(
            f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} &nbsp;|&nbsp; "
            f"Log <b>{analysis['filename']}</b> &nbsp;|&nbsp; Source <b>{analysis['source']}</b> &nbsp;|&nbsp; Vehicle <b>{analysis['vehicle']}</b>",
            styles["subtitle"],
        )
    )
    story.append(Spacer(1, 6))
    meta = [
        ["Log ID", analysis["log_id"], "Flight start (UTC)", analysis["start_time_utc"]],
        ["Duration", f"{analysis['duration_s']:.1f} s", "Sample rate", f"{analysis['sample_rate_hz']:.1f} Hz"],
        ["Health score", f"{analysis['health_score']:.1f} / 100", "Total anomalies", str(analysis["anomaly_count"])],
        ["Critical", str(analysis["severity_counts"]["critical"]), "High", str(analysis["severity_counts"]["high"])],
        ["Medium", str(analysis["severity_counts"]["medium"]), "Low", str(analysis["severity_counts"]["low"])],
    ]
    table = Table(meta, colWidths=[28 * mm, 58 * mm, 32 * mm, 52 * mm])
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d1d5db")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f4f6")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f3f4f6")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(table)
    story.append(Paragraph("1. Executive Summary", styles["h1"]))
    if analysis["anomaly_count"] == 0:
        summary = "No statistical anomalies were detected. The flight is within the learned signal envelope."
    else:
        worst = max(analysis["anomalies"], key=lambda a: SEVERITY_ORDER.get(a["severity"], 0))
        summary = (
            f"{analysis['anomaly_count']} anomalies were detected across {len(analysis['anomalies_by_type'])} subsystem(s). "
            f"The most severe event is <b>{worst['title']}</b> at T+{worst['start_s']:.1f}s "
            f"(severity: {worst['severity'].upper()}). Fleet health score is {analysis['health_score']:.1f}/100. "
            "Affected subsystems: " + ", ".join(analysis["anomalies_by_type"].keys()) + "."
        )
    story.append(Paragraph(summary, styles["body"]))
    story.append(Paragraph("2. Detected Anomalies", styles["h1"]))
    if not analysis["anomalies"]:
        story.append(Paragraph("None.", styles["body"]))
    else:
        rows = [["#", "Severity", "Start", "End", "Score", "Anomaly"]]
        for i, a in enumerate(analysis["anomalies"], 1):
            rows.append(
                [
                    str(i),
                    a["severity"].upper(),
                    f"{a['start_s']:.1f}s",
                    f"{a['end_s']:.1f}s",
                    f"{a['score']:.1f}",
                    Paragraph(a["title"], styles["small"]),
                ]
            )
        at = Table(rows, colWidths=[8 * mm, 18 * mm, 16 * mm, 16 * mm, 14 * mm, 98 * mm], repeatRows=1)
        at.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d1d5db")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        story.append(at)
    story.append(PageBreak())
    story.append(Paragraph("3. Fault Evidence &amp; Sensor Plots", styles["h1"]))
    for i, a in enumerate(analysis["anomalies"], 1):
        block = [
            Paragraph(f"3.{i} {a['title']} (T+{a['start_s']:.1f}s - T+{a['end_s']:.1f}s)", styles["h2"]),
            Paragraph(a["detail"], styles["body"]),
            Paragraph(
                "Metrics: "
                + "; ".join(f"{k} = {v}" for k, v in a.get("metrics", {}).items()),
                styles["small"],
            ),
        ]
        evidence = a.get("evidence", {})
        if evidence.get("t") and evidence.get("values"):
            block.append(_chart(evidence["t"], evidence["values"], band=(a["start_s"], a["end_s"]), label=evidence.get("channel", "signal")))
        if evidence.get("current"):
            block.append(_chart(evidence["current_t"], evidence["current"], color="#b45309", label="battery current (A)"))
        block.append(Paragraph("<b>Recommended checks:</b> " + "; ".join(a.get("recommendations", [])), styles["small"]))
        story.append(KeepTogether(block))
        story.append(Spacer(1, 4))
    story.append(Paragraph("4. Maintenance &amp; Compliance Checklist", styles["h1"]))
    checklist = [
        "Ground the aircraft and remove the propeller before inspection.",
        "Inspect airframe, motors, ESCs and flight-controller mounting for damage or looseness.",
        "Validate compass, GPS/RTK and EKF source-set health with a hover test.",
        "Measure battery per-cell voltage, internal resistance and connector temperature.",
        "Re-run this diagnostics pipeline after maintenance and attach the new report to the aircraft record.",
    ]
    for item in checklist:
        story.append(Paragraph(f"[ ] {item}", styles["body"]))
    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            "Compliance statement: this report was generated entirely offline from the supplied flight log. "
            "Detector outputs are decision-support evidence and do not replace certified maintenance or airworthiness release.",
            styles["small"],
        )
    )
    if signoff:
        story.append(Paragraph("5. Maintenance Sign-off", styles["h1"]))
        signoff_rows = [
            ["Signed by", signoff.get("actor", "unknown"), "Role", signoff.get("role", "maintainer")],
            ["Signed at (UTC)", signoff.get("signed_at", ""), "Note", signoff.get("note", "")],
        ]
        signoff_table = Table(signoff_rows, colWidths=[28 * mm, 58 * mm, 24 * mm, 60 * mm])
        signoff_table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d1d5db")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f4f6")),
                    ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f3f4f6")),
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        story.append(signoff_table)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out_path