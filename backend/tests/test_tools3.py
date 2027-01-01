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

import os  # noqa: E402

os.environ["CODE_EXEC"] = "off"
with c_factory() as c:
    head, user = register(c, "coder")
    first = c.get("/api/coding/problems", headers=head).json()[0]
    ok(first["total"] == 4 and "@@RESULTS@@" in first["harness"], "browser gets the test runner")
    ok(c.post("/api/coding/result", json={"problem_id": "C01", "passed": 4}, headers=head).status_code == 200, "save")
    ok(c.post("/api/coding/result", json={"problem_id": "C01", "passed": 9}, headers=head).status_code == 400, "too high")
    ok(
        "disabled" in c.post("/api/coding/submit", json={"problem_id": "C01", "code": "x=1"}, headers=head).json()["error"],
        "server still refuses to run code",
    )
    policy = c.get("/py-worker.js").headers["content-security-policy"]
    ok("cdn.jsdelivr.net" in policy and "'self' https" in policy, "worker policy")
    ok("jsdelivr" not in c.get("/api/health").headers["content-security-policy"], "rest of the site unchanged")

done("browser coding")

from modules import ratelimit  # noqa: E402

with c_factory() as c:
    big = "x" * (9 * 1024 * 1024)
    ok(c.post("/api/auth/login", content=big).status_code == 413, "large body refused")
    chunks = (b"x" * (1024 * 1024) for _ in range(10))
    r = c.post("/api/auth/login", content=chunks, headers={"content-type": "application/json"})
    ok(r.status_code in (400, 413), "large body without a length refused")
    ok(c.get("/api/health").status_code == 200, "server still fine")
ok(ratelimit.bucket_for("/api/resume/build/pdf", "POST") == "heavy", "costly route limited")
ok(ratelimit.bucket_for("/api/me", "GET") == "default", "normal route unchanged")

done("limits")

os.environ["REQUIRE_EMAIL"] = "on"
with c_factory() as c:
    new = {"username": "mailuser", "password": "Goodpass123", "confirm": "Goodpass123"}
    ok(c.post("/api/auth/register", json=new).status_code == 400, "email required")
    ok(c.post("/api/auth/register", json={**new, "email": "bad"}).status_code == 400, "bad email")
    r = c.post("/api/auth/register", json={**new, "email": "m@example.com"})
    ok(r.status_code == 200, "with email")
    head = {"Authorization": "Bearer " + r.json()["token"]}
    put = lambda pw, mail: c.put("/api/me/email", json={"password": pw, "email": mail}, headers=head).status_code
    ok(put("wrong", "n@example.com") == 400, "password needed")
    ok(put("Goodpass123", "n@example.com") == 200 and put("Goodpass123", "N@example.com") == 200, "change own email")

done("email")
