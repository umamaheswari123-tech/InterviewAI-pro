"""Resume builder (DOCX / PDF) and a 14-day study plan (JSON / calendar file)."""

import io
import re
from datetime import date, timedelta
from xml.sax.saxutils import escape

from fastapi import Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from modules import db, services
from modules.interview_engine import evaluate_answer

_BAD = re.compile(r"[^\t\n\x20-\ud7ff\ue000-\ufffd]")  # characters Word and PDF files cannot hold
_SECTIONS = (
    ("summary", "Summary"),
    ("skills", "Skills"),
    ("experience", "Experience"),
    ("projects", "Projects"),
    ("education", "Education"),
    ("certifications", "Certifications"),
)
_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class FollowUpIn(BaseModel):
    id: str = Field(max_length=60)
    answer: str = Field("", max_length=20000)


class ProposalIn(BaseModel):
    role: str = Field(min_length=2, max_length=80)
    type: str = Field(pattern="^(technical|behavioral)$")
    difficulty: str = Field(pattern="^(easy|medium|hard)$")
    question: str = Field(min_length=5, max_length=2000)
    model_answer: str = Field(min_length=5, max_length=6000)
    keywords: str = Field(min_length=2, max_length=1000)


class ResumeIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    contact: str = Field("", max_length=300)
    role: str = Field("", max_length=80)
    summary: str = Field("", max_length=1000)
    skills: str = Field("", max_length=1500)
    experience: str = Field("", max_length=4000)
    projects: str = Field("", max_length=4000)
    education: str = Field("", max_length=1500)
    certifications: str = Field("", max_length=1500)


def order_skills(skills, jd_text):
    """Skills named in the role's job description come first. Nothing is added or removed."""
    items = [s.strip() for s in re.split(r"[,\n]", skills) if s.strip()]
    jd = jd_text.lower()
    named = lambda s: bool(re.search(r"(?<!\w)" + re.escape(s.lower()) + r"(?!\w)", jd))
    return ", ".join(sorted(items, key=lambda s: not named(s)))


def _content(body):
    data = {k: _BAD.sub("", v).strip() for k, v in body.model_dump().items()}
    jd = next((c["jd_text"] for c in db.list_categories() if c["name"] == data["role"]), "")
    data["skills"] = order_skills(data["skills"], jd)
    parts = []
    for key, title in _SECTIONS:
        lines = [ln.strip().lstrip("-• ").strip() for ln in data[key].splitlines() if ln.strip()]
        if lines:
            bullets = key in ("experience", "projects", "certifications")
            parts.append((title, lines, bullets))
    return data, parts


def docx_bytes(data, parts):
    from docx import Document

    doc = Document()
    doc.add_heading(data["name"], 0)
    for line in (data["role"], data["contact"]):
        if line:
            doc.add_paragraph(line)
    for title, lines, bullets in parts:
        doc.add_heading(title, 1)
        for ln in lines:
            doc.add_paragraph(ln, style="List Bullet" if bullets else None)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def pdf_bytes(data, parts):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    st = getSampleStyleSheet()
    flow = [Paragraph(escape(data["name"]), st["Title"])]
    flow += [Paragraph(escape(x), st["Normal"]) for x in (data["role"], data["contact"]) if x]
    for title, lines, bullets in parts:
        flow.append(Paragraph(title, st["Heading2"]))
        flow += [Paragraph(escape(ln), st["Normal"], bulletText="•" if bullets else None) for ln in lines]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4).build(flow)
    return out.getvalue()


def study_plan(missed, start):
    """14 days: weak concepts in turn (most missed first), a mock interview on every 3rd day, aptitude on every 4th."""
    topics = [m["topic"] for m in missed] or ["your target role basics"]
    days, t = [], 0
    for n in range(1, 15):
        if n % 7 == 0:
            task = "Review this week's notes and redo your weakest question"
        elif n % 3 == 0:
            task = "Take one mock interview and read the feedback"
        elif n % 4 == 0:
            task = "Take one aptitude test"
        else:
            task = f"Study '{topics[t % len(topics)]}', then explain it aloud in 2 minutes"
            t += 1
        days.append({"day": n, "date": (start + timedelta(days=n - 1)).isoformat(), "task": task})
    return days


def to_ics(days, user_id):
    text = lambda s: s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ").replace("\r", " ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//InterviewAI Pro//Study plan//EN"]
    for d in days:
        day = date.fromisoformat(d["date"])
        lines += [
            "BEGIN:VEVENT",
            f"UID:plan-{user_id}-{d['date']}@interviewai",
            f"DTSTAMP:{date.today():%Y%m%d}T000000Z",
            f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
            f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
            "SUMMARY:" + text(d["task"])[:200],
            "END:VEVENT",
        ]
    return "\r\n".join(lines + ["END:VCALENDAR", ""])


def register(app, current_user, faculty_user):

    @app.post("/api/voice/follow-up")
    def follow_up(body: FollowUpIn, user=Depends(current_user)):
        """One follow-up about the first key idea the answer did not mention."""
        q = services.find_question(body.id)
        if not q:
            raise HTTPException(404, "Question not found.")
        missed = evaluate_answer(q, body.answer)["missed_keywords"] if body.answer.strip() else []
        return {"question": f"You did not mention {missed[0]}. How does it relate to your answer?" if missed else None}

    @app.post("/api/faculty/questions")
    def propose_question(body: ProposalIn, user=Depends(faculty_user)):
        """Saved inactive. An admin reads it and presses Activate before students see it."""
        words = [k.strip() for k in body.keywords.split(",") if k.strip()]
        if not (words and body.role.strip() and body.question.strip() and body.model_answer.strip()):
            raise HTTPException(400, "Fill every field.")
        db.add_question(body.role, body.type, body.difficulty, body.question, body.model_answer, words, created_by=user["id"], active=0)
        db.add_audit(user["username"], "question.propose", body.role)
        return {"ok": True}

    @app.post("/api/resume/build/{kind}")
    def build_resume(kind: str, body: ResumeIn, user=Depends(current_user)):
        if kind not in ("docx", "pdf"):
            raise HTTPException(404, "Unknown format.")
        data, parts = _content(body)
        try:
            out = docx_bytes(data, parts) if kind == "docx" else pdf_bytes(data, parts)
        except Exception as e:
            if type(e).__name__ != "LayoutError":
                raise
            raise HTTPException(400, "A line is too long to fit on a page. Please shorten it.")
        return Response(
            out,
            media_type=_DOCX if kind == "docx" else "application/pdf",
            headers={"Content-Disposition": f'attachment; filename="resume.{kind}"'},
        )

    def plan_for(user):
        return study_plan(services.dashboard(user["id"])["missed_concepts"], date.today())

    @app.get("/api/study-plan")
    def get_plan(user=Depends(current_user)):
        return plan_for(user)

    @app.get("/api/study-plan.ics")
    def get_plan_ics(user=Depends(current_user)):
        return Response(
            to_ics(plan_for(user), user["id"]),
            media_type="text/calendar",
            headers={"Content-Disposition": 'attachment; filename="study_plan.ics"'},
        )
