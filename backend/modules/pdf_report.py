"""
PDF session report (reportlab, fully offline).

    generate_session_pdf(role, summary, evaluations) -> bytes
"""

import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _p(text, style):
    return Paragraph(escape(str(text)), style)


def generate_session_pdf(role, summary, evaluations):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title="InterviewAI Pro - Session Report",
    )
    base = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=base["Title"], fontSize=20, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=base["Heading2"], spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("b", parent=base["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("s", parent=body, fontSize=9, textColor=colors.HexColor("#444444"))

    story = [
        _p("InterviewAI Pro - Mock Interview Report", title),
        _p(f"Target role: {role}", body),
        _p(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", small),
        Spacer(1, 10),
        _p("Scorecard", h2),
    ]

    rows = [
        ["Overall", "Relevance", "Keyword coverage", "Confidence", "Clarity"],
        [
            f"{summary['avg_overall_score']}%",
            f"{summary['avg_relevance']}%",
            f"{summary['avg_keyword_coverage']}%",
            f"{summary['avg_confidence']}%",
            f"{summary['avg_clarity']}%",
        ],
    ]
    table = Table(rows, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story += [
        table,
        Spacer(1, 6),
        _p(f"Strongest: {summary['strongest_question']} ({summary['strongest_score']}%)", body),
        _p(f"Needs work: {summary['weakest_question']} ({summary['weakest_score']}%)", body),
        _p("Question-by-question breakdown", h2),
    ]

    for i, ev in enumerate(evaluations, start=1):
        story.append(_p(f"Q{i}. {ev['question']}", ParagraphStyle("q", parent=body, fontName="Helvetica-Bold")))
        story.append(
            _p(
                f"Overall {ev['overall_score']}%  |  Relevance {ev['relevance_score']}%  |  "
                f"Coverage {ev['keyword_coverage']}%  |  Confidence {ev['confidence_score']}%  |  "
                f"Clarity {ev['clarity_score']}%",
                small,
            )
        )
        if ev.get("matched_keywords"):
            story.append(_p("Covered: " + ", ".join(ev["matched_keywords"]), small))
        if ev.get("missed_keywords"):
            story.append(_p("Missed: " + ", ".join(ev["missed_keywords"]), small))
        for tip in ev.get("feedback", []):
            story.append(_p("- " + tip, body))
        story.append(Spacer(1, 8))

    story.append(Spacer(1, 6))
    story.append(
        _p(
            "Scores are explainable proxies produced offline (TF-IDF similarity, concept coverage, "
            "filler/hedge detection, readability). They are practice feedback, not a hiring decision.",
            small,
        )
    )
    integ = summary.get("integrity")
    if integ:
        if integ.get("monitored"):
            story += [
                _p("Integrity monitoring", h2),
                _p(
                    f"Integrity score: {integ['score']}/100 (risk: {integ['risk']}). "
                    f"{integ['frames_checked']} camera frames checked, "
                    f"{integ['incident_count']} incident(s).",
                    body,
                ),
            ]
            for k, v in integ.get("counts", {}).items():
                story.append(_p(f"- {v['label']}: {v['incidents']}", small))
            story.append(_p(integ.get("message", ""), small))
        else:
            story += [_p("Integrity monitoring", h2), _p(integ.get("message", "Not monitored."), small)]
    bl = summary.get("body_language")
    if bl:
        story.append(_p("Non-verbal (body language) summary", h2))
        if bl.get("available"):
            story.append(
                _p(
                    f"Non-verbal score: {bl['non_verbal_score']}/100 from {bl['samples']} camera samples. "
                    f"Screen contact {bl['eye_contact_pct']}%, posture {bl['posture_label']}, "
                    f"movement {bl['movement_label']}, smile detected in {bl['smile_pct']}% of samples.",
                    body,
                )
            )
            for tip in bl["tips"]:
                story.append(_p("- " + tip, small))
            story.append(_p(bl["note"], small))
        else:
            story.append(_p(bl["message"], small))
    doc.build(story)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Progress report across ALL sessions (with graphs)
# ---------------------------------------------------------------------------
def _chart_png(series, title, ylabel="Score (%)", labels=None):
    """Return PNG bytes of a line chart. `series` = {name: [values]}."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.6, 3.0), dpi=150)
    for name, values in series.items():
        ax.plot(range(1, len(values) + 1), values, marker="o", linewidth=1.8, label=name)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Attempt")
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=10)
    ax.grid(alpha=0.3)
    if len(series) > 1:
        ax.legend(fontsize=7, loc="lower right")
    ax.set_xticks(range(1, max(len(v) for v in series.values()) + 1))
    fig.tight_layout()
    out = io.BytesIO()
    fig.savefig(out, format="png")
    plt.close(fig)
    return out.getvalue()


def generate_progress_pdf(username, sessions, aptitude_results):
    """Progress report for one user: trend graphs, session table, aptitude/coding table, weak concepts.
    sessions: [{timestamp, role, summary, evaluations}]   aptitude_results: [{timestamp, category, score, total, percent}]"""
    from collections import Counter
    from reportlab.platypus import Image

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title="InterviewAI Pro - Progress Report",
    )
    base = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=base["Title"], fontSize=20, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=base["Heading2"], spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("b", parent=base["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("s", parent=body, fontSize=9, textColor=colors.HexColor("#444444"))

    def grid(rows, header_bg="#1f4e79"):
        t = Table(rows, hAlign="LEFT", repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        return t

    story = [
        _p("InterviewAI Pro - Progress Report", title),
        _p(f"Candidate account: {username}", body),
        _p(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", small),
        Spacer(1, 8),
    ]

    if not sessions and not aptitude_results:
        story.append(_p("No sessions recorded yet.", body))
        doc.build(story)
        return buf.getvalue()

    if sessions:
        s = [x["summary"] for x in sessions]
        story.append(_p("Mock interview progress", h2))
        story.append(
            _p(
                f"{len(sessions)} session(s). Latest overall score: {s[-1]['avg_overall_score']}%. "
                f"Average overall score: {round(sum(i['avg_overall_score'] for i in s) / len(s), 1)}%.",
                body,
            )
        )
        story.append(
            Image(
                io.BytesIO(
                    _chart_png(
                        {
                            "Overall": [i["avg_overall_score"] for i in s],
                            "Relevance": [i["avg_relevance"] for i in s],
                            "Confidence": [i["avg_confidence"] for i in s],
                            "Clarity": [i["avg_clarity"] for i in s],
                        },
                        "Interview score trend",
                    )
                ),
                width=16 * cm,
                height=7.3 * cm,
            )
        )
        rows = [["#", "Date", "Role", "Overall", "Relevance", "Coverage", "Confidence", "Clarity"]]
        for n, x in enumerate(sessions, start=1):
            m = x["summary"]
            rows.append(
                [
                    n,
                    x["timestamp"],
                    x["role"][:24],
                    f"{m['avg_overall_score']}%",
                    f"{m['avg_relevance']}%",
                    f"{m['avg_keyword_coverage']}%",
                    f"{m['avg_confidence']}%",
                    f"{m['avg_clarity']}%",
                ]
            )
        story.append(grid(rows))
        missed = Counter()
        for x in sessions:
            for ev in x.get("evaluations", []):
                for kw in ev.get("missed_keywords", []) or []:
                    missed[str(kw).lower()] += 1
        if missed:
            story.append(_p("Concepts you keep missing", h2))
            story.append(_p(", ".join(f"{k} (x{v})" for k, v in missed.most_common(10)), body))

    if aptitude_results:
        story.append(_p("Aptitude and coding results", h2))
        story.append(
            Image(
                io.BytesIO(_chart_png({"Score": [a["percent"] for a in aptitude_results]}, "Aptitude / coding score trend")),
                width=16 * cm,
                height=7.3 * cm,
            )
        )
        rows = [["#", "Date", "Section", "Score", "Percent"]]
        for n, a in enumerate(aptitude_results, start=1):
            rows.append([n, a["timestamp"], a["category"], f"{a['score']}/{a['total']}", f"{a['percent']}%"])
        story.append(grid(rows, "#2e7d32"))

    story += [Spacer(1, 8), _p("Scores are practice feedback produced offline, not a hiring decision.", small)]
    doc.build(story)
    return buf.getvalue()


def generate_resume_pdf(analysis, filename=""):
    """One-page-style PDF of a resume analysis (score, categories, fixes, job match, role fit)."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title="InterviewAI Pro - Resume Report",
    )
    base = getSampleStyleSheet()
    title = ParagraphStyle("rt", parent=base["Title"], fontSize=20, spaceAfter=6)
    h2 = ParagraphStyle("rh2", parent=base["Heading2"], spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("rb", parent=base["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("rs", parent=body, fontSize=9, textColor=colors.HexColor("#555555"))
    rs, res = analysis["resume_score"], analysis.get("result")
    fl = [
        _p("Resume Report", title),
        _p(f"{filename or 'Resume'} - {datetime.now().strftime('%Y-%m-%d %H:%M')}", small),
        Spacer(1, 8),
        _p(f"Resume score: {rs['score']}/100 ({rs['grade']})", h2),
        _p(rs["summary"], body),
    ]
    rows = [["Category", "Score"]] + [[c["name"], f"{c['score']} / {c['max']}"] for c in rs["categories"]]
    t = Table(rows, colWidths=[11 * cm, 4 * cm])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    fl += [Spacer(1, 6), t]
    if rs["top_fixes"]:
        fl.append(_p("Fix these first", h2))
        fl += [_p(f"{i}. {f}", body) for i, f in enumerate(rs["top_fixes"], 1)]
    for c in rs["categories"]:
        bad = [k for k in c["checks"] if k["status"] != "pass"]
        if bad:
            fl.append(_p(c["name"], h2))
            for k in bad:
                fl.append(_p(f"{'Missing' if k['status'] == 'fail' else 'Partly'}: {k['name']} ({k['points']}/{k['max']})", body))
                fl.append(_p(f"Why: {k['why']}  Fix: {k['fix']}", small))
    if analysis.get("bullet_tips"):
        fl.append(_p("Bullet points to rewrite", h2))
        for b in analysis["bullet_tips"]:
            fl.append(_p(f"Line: {b['line']}", body))
            fl.append(_p("Issues: " + " ".join(b["issues"]), small))
            fl.append(_p(f"Pattern: {b['example']}", small))
    if res:
        fl.append(_p(f"Job match: {analysis['target']['label']} ({analysis['target']['source']})", h2))
        fl.append(
            _p(
                f"Overall {res['final_score']}% | skill overlap {res['skill_overlap_score']}% | text similarity {res['text_match_score']}%",
                body,
            )
        )
        fl.append(_p("Matched: " + (", ".join(res["matched_skills"]) or "none"), body))
        fl.append(_p("Missing: " + (", ".join(res["missing_skills"]) or "none"), body))
    fits = [x for x in analysis.get("suggested_roles", []) if x["match"] >= 20]
    if fits:
        fl.append(_p("Roles that fit your resume", h2))
        fl += [_p(f"{x['role']} ({x['domain']}): {x['match']}% of its skills", body) for x in fits]
    fl += [Spacer(1, 10), _p("Practice feedback from rule-based checks. It is not how any employer's ATS scores a resume.", small)]
    doc.build(fl)
    return buf.getvalue()
