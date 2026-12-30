"""Resume builder and study plan."""
import io
from datetime import date

from test_phase1 import c_factory, done, ok, register

from api.tools3 import order_skills, study_plan, to_ics

ok(order_skills("Excel, SQL, Python", "needs python and sql") == "SQL, Python, Excel", "role skills first, none lost")
days = study_plan([{"topic": "gil"}], date(2026, 12, 30))
ok(len(days) == 14 and days[-1]["date"] == "2027-01-12", "14 days across a year end")
ics = to_ics(days, 1)
ok(ics.count("BEGIN:VEVENT") == 14 and "\\," in ics, "calendar events, commas escaped")

with c_factory() as c:
    head, _ = register(c, "builder")
    body = {"name": "Test <b>& Co", "projects": "- Built <x> & y\x00\x0b", "skills": "Python", "role": "Python Developer"}
    d = c.post("/api/resume/build/docx", json=body, headers=head)
    ok(d.status_code == 200, "docx with markup and control characters")
    from docx import Document
    text = "\n".join(p.text for p in Document(io.BytesIO(d.content)).paragraphs)
    ok("Test <b>& Co" in text and "Built <x> & y" in text, "text kept as typed")
    ok(c.post("/api/resume/build/pdf", json=body, headers=head).content.startswith(b"%PDF"), "pdf")
    huge = {"name": "Long", "projects": "word " * 800, "summary": "w" * 1000}
    ok(c.post("/api/resume/build/pdf", json=huge, headers=head).status_code in (200, 400), "very long text never crashes")
    ok(c.post("/api/resume/build/exe", json=body, headers=head).status_code == 404, "bad format")
    ok(c.post("/api/resume/build/pdf", json=body).status_code == 401, "login needed")
    ok(len(c.get("/api/study-plan", headers=head).json()) == 14, "plan for a new user")
    ok(c.get("/api/study-plan.ics", headers=head).text.startswith("BEGIN:VCALENDAR"), "ics")

done("tools")
