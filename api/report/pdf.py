"""PDF rendering of the report from the stored report JSON (ReportLab).

The prototype plan names WeasyPrint; WeasyPrint needs native GTK/Pango libraries that are
awkward on Windows, so the prototype renders with ReportLab from the same data. The report
service can switch to HTML + WeasyPrint in production without touching the data model.
"""

import io
from typing import Any, Dict
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PURPLE = colors.HexColor("#381574")


def _p(text: Any, style) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def render_report_pdf(report: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title="PrepWise Interview Report")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=PURPLE, fontSize=20)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=PURPLE, spaceBefore=10)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11)

    s = report["scores"]
    story = [
        _p("PrepWise Interview Report", h1),
        _p(f"{report['company']} · {report['role']} · {report['persona'].capitalize()} interviewer"
           + (" (simulation)" if report.get("persona_is_simulation") else ""), body),
        Spacer(1, 6),
        _p(f"Interview Readiness Score: {report['irs']:.1f} / 100", h2),
    ]
    rows = [["Technical (40%)", "Communication (30%)", "Confidence (20%)", "Behavioral (10%)"],
            [f"{s['technical']:.1f}", f"{s['communication']:.1f}", f"{s['confidence']:.1f}", f"{s['behavioral']:.1f}"]]
    t = Table(rows, hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), PURPLE), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                           ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story += [t]
    r = report["radar"]
    story += [_p("Radar: " + " · ".join(f"{k.replace('_', ' ')} {v:.0f}" for k, v in r.items()), small)]

    story += [_p("Strengths", h2)] + [_p(f"• {x}", body) for x in (report["strengths"] or ["None identified yet."])]
    story += [_p("Weak areas", h2)] + [_p(f"• {x}", body) for x in (report["weak_areas"] or ["None identified."])]

    story += [_p("Per-question results", h2)]
    data = [["#", "Round", "Level", "Score", "Question"]]
    for q in report["per_question"]:
        data.append([q["turn_index"] + 1, q["round"], q["difficulty"], f"{(q['score'] or 0):.1f}", Paragraph(escape(q["question"][:110]), small)])
    tq = Table(data, colWidths=[8 * mm, 20 * mm, 18 * mm, 14 * mm, 110 * mm], repeatRows=1, hAlign="LEFT")
    tq.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), PURPLE), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                            ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                            ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [tq]

    if report["failure_replay"]:
        story += [_p("Failure Replay", h2)]
        for f in report["failure_replay"]:
            story += [_p(f"Q{f['turn_index'] + 1} ({f['score']:.1f}/10) at ~{f['t_offset_sec']}s: {f['question']}", body),
                      _p(f"Your answer: {f['answer'] or '(no answer)'}", small),
                      _p(f"Better answer: {f['better_answer']}", small), Spacer(1, 4)]
    if report["roadmap"]:
        story += [_p("Improvement roadmap", h2)]
        for item in report["roadmap"]:
            links = "; ".join(f"{x['title']} ({x['url']})" for x in item["resources"]) or item["note"]
            story += [_p(f"• {item['area']}: {links}", small)]
    ats = report.get("ats")
    if ats:
        story += [_p(f"ATS score: {ats['score']} / 100", h2)] + [_p(f"• {x}", small) for x in ats.get("tips", [])]
    doc.build(story)
    return buf.getvalue()
