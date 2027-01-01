"""Recovery code, resume history/report, bullet coach, spaced revision, readiness, simulation, CSV import,
analytics, rate limiter, optional AI coach.    python backend/tests/test_features.py"""

import os

os.environ["REQUIRE_EMAIL"] = "off"  # this file registers test users without email
import sys
import tempfile
from datetime import datetime, timedelta

os.environ["RATE_LIMIT"] = "off"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or ("sqlite:///" + os.path.join(tempfile.mkdtemp(), "f.db"))
if os.environ.get("TEST_DATABASE_URL"):  # run against a real PostgreSQL / MySQL: start from empty tables
    from modules import db as _db0

    _db0.metadata.drop_all(_db0.engine)
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
from fastapi.testclient import TestClient
from api.main import app
from modules import ai_coach, db, ratelimit, readiness, revision
from modules.bullet_tips import bullet_tips

P = 0


def check(c, m):
    global P
    assert c, "FAILED: " + m
    P += 1


RESUME = b"""JANE DOE
Hyderabad | +91 98765 43210 | jane@gmail.com | github.com/jane | linkedin.com/in/jane
SKILLS
Python, SQL, Flask, Pandas, Git
PROJECTS
- Responsible for the website of the college.
- Worked on a machine learning model for data.
- Built a classifier that reached 94% accuracy on 18000 records.
EDUCATION
B.Tech Computer Science, ABC Institute, 2023 - 2027, CGPA 8.0
"""

with TestClient(app) as c:
    # ---------------------------------------------------------- recovery code
    r = c.post("/api/auth/register", json={"username": "admin1", "password": "Goodpass1", "confirm": "Goodpass1", "email": ""})
    code = r.json()["recovery_code"]
    check(len(code) == 14 and code.count("-") == 2 and "recovery_code" not in r.json()["user"], "register returns a one-time recovery code")
    H = {"Authorization": "Bearer " + r.json()["token"]}
    r2 = c.post("/api/auth/register", json={"username": "ravi", "password": "Goodpass1", "confirm": "Goodpass1", "email": ""})
    H2 = {"Authorization": "Bearer " + r2.json()["token"]}
    bad = c.post("/api/auth/reset", json={"username": "ravi", "recovery_code": "AAAA-AAAA-AAAA", "new_password": "Newpass22"})
    check(bad.status_code == 400 and "not correct" in bad.json()["detail"], "wrong recovery code is refused")
    check(
        c.post("/api/auth/reset", json={"username": "nobody", "recovery_code": code, "new_password": "Newpass22"}).json()["detail"]
        == bad.json()["detail"],
        "same message for unknown user",
    )
    weak = c.post("/api/auth/reset", json={"username": "ravi", "recovery_code": r2.json()["recovery_code"], "new_password": "short"})
    check(weak.status_code == 400 and "8 characters" in weak.json()["detail"], "weak new password refused")
    ok = c.post(
        "/api/auth/reset", json={"username": "ravi", "recovery_code": r2.json()["recovery_code"].lower(), "new_password": "Newpass22"}
    )
    check(
        ok.status_code == 200 and ok.json()["recovery_code"] != r2.json()["recovery_code"],
        "reset works (code is case-insensitive) and issues a new code",
    )
    check(c.get("/api/me", headers=H2).status_code == 401, "the old session is signed out by the reset")
    lg = c.post("/api/auth/login", json={"username": "ravi", "password": "Newpass22"})
    check(lg.status_code == 200, "login with the new password")
    H2 = {"Authorization": "Bearer " + lg.json()["token"]}
    check(
        c.post(
            "/api/auth/reset", json={"username": "ravi", "recovery_code": r2.json()["recovery_code"], "new_password": "Another33"}
        ).status_code
        == 400,
        "an used recovery code cannot be reused",
    )
    check(c.post("/api/me/recovery-code", headers=H2, json={"password": "wrong"}).status_code == 400, "new code needs the password")
    check(c.post("/api/me/recovery-code", headers=H2, json={"password": "Newpass22"}).status_code == 200, "regenerate recovery code")
    uid = c.get("/api/me", headers=H2).json()["id"]
    check(c.put(f"/api/admin/users/{uid}/password", headers=H2).status_code == 403, "only admins can reset a password")
    t = c.put(f"/api/admin/users/{uid}/password", headers=H).json()
    lg = c.post("/api/auth/login", json={"username": "ravi", "password": t["temporary_password"]})
    check(lg.status_code == 200, "admin temporary password works")
    H2 = {"Authorization": "Bearer " + lg.json()["token"]}

    # ---------------------------------------------------------- resume history + report
    a1 = c.post("/api/resume/analyze", headers=H, data={}, files={"file": ("r.txt", RESUME, "text/plain")}).json()
    check(a1["history"]["previous_score"] is None and a1["history"]["id"], "first analysis is stored")
    check(a1["bullet_tips"] and any("weak phrase" in " ".join(b["issues"]) for b in a1["bullet_tips"]), "bullet coach flags weak lines")
    a2 = c.post(
        "/api/resume/analyze", headers=H, data={}, files={"file": ("r.txt", RESUME + b"\nCERTIFICATIONS\nPython, XYZ 2026\n", "text/plain")}
    ).json()
    check(
        a2["history"]["previous_score"] == a1["resume_score"]["score"] and a2["history"]["delta"] is not None,
        "second analysis is compared with the first",
    )
    hist = c.get("/api/resume/history", headers=H).json()
    check(len(hist) == 2 and "analysis_json" not in hist[0], "history list is light (no full analysis)")
    stored = db.get_resume_analysis(c.get("/api/me", headers=H).json()["id"], hist[-1]["id"])["analysis"]
    check(
        "excerpt" not in stored["ats_preview"] and "JANE DOE" not in str(stored["ats_preview"]),
        "the extracted resume text is NOT stored in the database",
    )
    full = c.get(f"/api/resume/history/{hist[0]['id']}", headers=H).json()
    check(full["analysis"]["resume_score"]["score"] == hist[0]["score"], "stored analysis can be reopened")
    check(c.get(f"/api/resume/history/{hist[0]['id']}", headers=H2).status_code == 404, "another user cannot open it")
    pdf = c.get(f"/api/resume/history/{hist[0]['id']}/report.pdf", headers=H)
    check(pdf.status_code == 200 and pdf.content[:4] == b"%PDF", "resume report is a PDF")

    # ---------------------------------------------------------- bullet coach
    tips = bullet_tips(
        "- Responsible for the college website.\n- Built a classifier with 94% accuracy on 18000 records.\n- Worked on some stuff for the team in college\nSKILLS\nPython"
    )
    check(
        len(tips) == 2 and all("<add a real number" in t["example"] for t in tips),
        "weak bullets get a pattern, good bullets are left alone",
    )
    check(not any(t["line"].startswith("Built a classifier") for t in tips), "a strong bullet is not flagged")

    # ---------------------------------------------------------- revision (spaced repetition)
    now = datetime(2026, 12, 1, 10, 0)
    check(revision.review(uid, "py01", "Python Developer", 80, now)["status"] == "ignored", "a good first answer is not queued")
    check(revision.review(uid, "py01", "Python Developer", 40, now)["status"] == "queued", "a weak answer is queued for tomorrow")
    check(not revision.due(uid, now=now) and len(revision.due(uid, now=now + timedelta(days=1, minutes=1))) == 1, "it is due after a day")
    seq = [revision.review(uid, "py01", "Python Developer", 90, now)["next_in_days"] for _ in range(2)]
    check(seq == [1, 3], f"good reviews push the next review away ({seq})")
    check(revision.review(uid, "py01", "Python Developer", 30, now)["next_in_days"] == 1, "a bad review resets to 1 day")
    last = None
    for _ in range(4):
        last = revision.review(uid, "py01", "Python Developer", 95, now)
    check(last["status"] == "mastered" and db.revision_get(uid, "py01") is None, "4 good reviews in a row graduate the question")
    # through the API
    qs = c.post("/api/interview/start", headers=H2, json={"role": "Python Developer", "n": 3}).json()["questions"]
    sub = c.post(
        "/api/interview/submit",
        headers=H2,
        json={"role": "Python Developer", "answers": [{"id": q["id"], "answer": "I do not know."} for q in qs]},
    )
    check(sub.status_code == 200, "interview submit still works")
    rq = c.get("/api/revision", headers=H2).json()
    check(rq["counts"]["total"] >= 1, "weak interview answers enter the revision queue automatically")
    first = db.revision_get(uid, qs[0]["id"])
    check(first is not None, "queued question is stored")
    db.revision_save(uid, qs[0]["id"], "Python Developer", "2000-01-01 00:00", 1, 2.5, 0, 40)
    rq = c.get("/api/revision", headers=H2).json()
    check(rq["items"] and "model_answer" not in rq["items"][0], "due items are returned without the answer")
    ans = c.post("/api/revision/answer", headers=H2, json={"id": rq["items"][0]["id"], "answer": "I do not know."}).json()
    check(ans["model_answer"] and ans["revision"]["status"] == "scheduled", "answering shows the model answer and reschedules")
    check(c.post("/api/revision/answer", headers=H2, json={"id": "nope", "answer": "x"}).status_code == 404, "unknown question 404")

    # ---------------------------------------------------------- readiness + simulation
    rd = c.get("/api/readiness", headers=H2).json()
    check(0 <= rd["score"] <= 100 and len(rd["components"]) == 5 and rd["coverage"] > 0, "readiness is computed")
    rd0 = readiness.compute(10**6)
    check(
        rd0["score"] == 0 and rd0["level"] == "Not started" and rd0["coverage"] == 0 and rd0["next_actions"],
        "a new learner is 'Not started', not punished",
    )
    rdA = c.get("/api/readiness", headers=H).json()
    resume_comp = [x for x in rdA["components"] if x["name"] == "Resume"][0]
    check(resume_comp["value"] == hist[-1]["score"], "latest resume score feeds readiness")
    sim = c.post("/api/simulation/save", headers=H, json={"aptitude_pct": 80, "technical_score": 60, "hr_score": 70}).json()
    check(
        sim["score"] == round((25 * 80 + 45 * 60 + 30 * 70) / 100) and not sim["skipped"], f"simulation score is weighted ({sim['score']})"
    )
    part = c.post("/api/simulation/save", headers=H, json={"technical_score": 50}).json()
    check(part["score"] == 50 and len(part["skipped"]) == 2, "a skipped round is not counted as zero")
    check(c.post("/api/simulation/save", headers=H, json={}).status_code == 400, "empty simulation refused")
    check(c.post("/api/simulation/save", headers=H, json={"hr_score": 140}).status_code == 422, "invalid score refused")
    check(len(c.get("/api/simulation/history", headers=H).json()) == 2, "simulation history")

    # ---------------------------------------------------------- admin import + analytics
    csv_ok = (
        "role,type,difficulty,question,model_answer,keywords\n"
        "Python Developer,technical,easy,What is a list comprehension in Python?,A list comprehension builds a list in one expression from an iterable with an optional filter.,list;comprehension;iterable\n"
        "Bad Role,wrongtype,easy,What is this?,Some model answer that is long enough here.,a;b\n"
        "Python Developer,technical,hard,Short?,x,k\n"
    )
    imp = c.post("/api/admin/questions/import", headers=H, files={"file": ("q.csv", csv_ok.encode(), "text/csv")}).json()
    check(imp["added"] == 1 and len(imp["errors"]) == 2, f"CSV import adds good rows and reports bad ones: {imp}")
    check(
        c.post("/api/admin/questions/import", headers=H, files={"file": ("q.csv", b"a,b\n1,2\n", "text/csv")}).status_code == 400,
        "CSV with wrong columns refused",
    )
    # hostile files never crash the importer
    for name, blob in (
        ("binary", os.urandom(4000)),
        ("nul bytes", b"role,type\x00,difficulty\n" + b"\x00" * 500),
        ("empty", b""),
        ("only header", b"role,type,difficulty,question,model_answer,keywords\n"),
    ):
        rr = c.post("/api/admin/questions/import", headers=H, files={"file": ("q.csv", blob, "text/csv")})
        check(rr.status_code in (200, 400), f"CSV import survives a {name} file ({rr.status_code})")
    many = "role,type,difficulty,question,model_answer,keywords\n" + "".join(
        f"Python Developer,technical,easy,Question number {i} about lists?,A long enough model answer for question {i} here.,list\n"
        for i in range(520)
    )
    big = c.post("/api/admin/questions/import", headers=H, files={"file": ("q.csv", many.encode(), "text/csv")}).json()
    check(big["added"] == 500 and any("first 500" in e for e in big["errors"]), f"import stops at 500 rows ({big['added']})")
    exact = "role,type,difficulty,question,model_answer,keywords\n" + "".join(
        f"Java Developer,technical,easy,Another question {i} about classes?,Another long enough model answer {i} here.,class\n"
        for i in range(3)
    )
    ex = c.post("/api/admin/questions/import", headers=H, files={"file": ("q.csv", exact.encode(), "text/csv")}).json()
    check(ex["added"] == 3 and not ex["errors"], "a small file reports no warning")
    check(
        c.post("/api/admin/questions/import", headers=H2, files={"file": ("q.csv", csv_ok.encode(), "text/csv")}).status_code == 403,
        "import is admin only",
    )
    an = c.get("/api/admin/analytics", headers=H).json()
    check(
        an["roles"] and an["roles"][0]["role"] == "Python Developer" and an["roles"][0]["attempts"] >= 1,
        "analytics lists roles with attempts",
    )
    c.post(
        "/api/interview/submit",
        headers=H2,
        json={"role": "Python Developer", "answers": [{"id": q["id"], "answer": "unknown"} for q in qs]},
    )
    an = c.get("/api/admin/analytics", headers=H).json()
    check(an["hardest_questions"] and an["hardest_questions"][0]["attempts"] >= 2, "hardest questions need 2+ attempts")
    check(c.get("/api/admin/analytics", headers=H2).status_code == 403, "analytics is admin only")

    # ---------------------------------------------------------- AI coach (optional)
    os.environ.pop("ANTHROPIC_API_KEY", None)
    check(c.get("/api/ai/status", headers=H).json() == {"enabled": False}, "AI coach is off by default")
    check(
        c.post("/api/ai/coach", headers=H, json={"kind": "answer", "question": "q", "answer": "a long enough answer here"}).status_code
        == 503,
        "AI coach refuses when not configured",
    )
    os.environ["ANTHROPIC_API_KEY"] = "test-key"
    sent = {}

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"content":[{"type":"text","text":"Good start. Add an example."}]}'

    def fake_urlopen(req, timeout=0):
        sent["url"], sent["key"], sent["body"] = req.full_url, req.headers.get("X-api-key"), req.data
        return FakeResp()

    ai_coach.urllib.request.urlopen = fake_urlopen
    out = c.post(
        "/api/ai/coach",
        headers=H,
        json={"kind": "answer", "question": "What is OOP?", "answer": "Objects and classes together.", "role": "Python Developer"},
    ).json()
    check(
        out["text"].startswith("Good start") and sent["url"].startswith("https://api.anthropic.com/") and sent["key"] == "test-key",
        "AI coach builds a correct request (mocked, not tested against the live service)",
    )
    check(b"Never invent" in sent["body"], "the prompt forbids inventing facts")
    check(
        c.post("/api/ai/coach", headers=H, json={"kind": "answer", "question": "q", "answer": "short"}).status_code == 400,
        "empty answer refused",
    )

    def boom(req, timeout=0):
        raise OSError("network down")

    ai_coach.urllib.request.urlopen = boom
    check(
        c.post("/api/ai/coach", headers=H, json={"kind": "bullets", "bullets": ["Did things"]}).status_code == 502,
        "AI failure becomes a clean 502",
    )
    os.environ.pop("ANTHROPIC_API_KEY", None)

    # ---------------------------------------------------------- clearing history clears the new data too
    check(c.delete("/api/me/history", headers=H).status_code == 200, "clear history")
    check(
        c.get("/api/resume/history", headers=H).json() == [] and c.get("/api/simulation/history", headers=H).json() == [],
        "resume + simulation history cleared",
    )

# ---------------------------------------------------------------- rate limiter
rl = ratelimit.RateLimiter(3, 60)
check([rl.allow("a", now=t) for t in (0, 1, 2, 3)] == [True, True, True, False], "limiter blocks the 4th request in a window")
check(rl.allow("a", now=61) and rl.allow("b", now=3), "window slides and clients are separate")
check(ratelimit.bucket_for("/api/auth/login", "POST") == "auth" and ratelimit.bucket_for("/", "GET") is None, "buckets")
os.environ["RATE_LIMIT"] = "on"
ratelimit.LIMITERS["auth"] = ratelimit.RateLimiter(3, 60)
with TestClient(app) as c2:
    codes = [c2.post("/api/auth/login", json={"username": "x", "password": "y"}).status_code for _ in range(5)]
    check(codes[:3] == [401, 401, 401] and codes[3:] == [429, 429], f"login is rate limited: {codes}")
check(ratelimit.enabled(), "enabled by default")

# ---------------------------------------------------------------- unhandled errors never leak a stack trace
os.environ["RATE_LIMIT"] = "off"
import api.main as m


def _explode(user_id):
    raise RuntimeError("secret internal detail")


real = db.list_resume_analyses
db.list_resume_analyses = _explode
with TestClient(m.app, raise_server_exceptions=False) as c3:
    tok = c3.post("/api/auth/login", json={"username": "admin1", "password": "Goodpass1"}).json()["token"]
    r = c3.get("/api/resume/history", headers={"Authorization": "Bearer " + tok})
    check(
        r.status_code == 500 and "secret" not in r.text and "reference" in r.json()["detail"],
        f"500 shows only a reference ({r.status_code} {r.text[:120]})",
    )
db.list_resume_analyses = real

# ================================================================ security round
import importlib.util, io as _io, zipfile

os.environ["RATE_LIMIT"] = "off"
with TestClient(app) as c:

    def reg(name):
        r = c.post("/api/auth/register", json={"username": name, "password": "Goodpass1", "confirm": "Goodpass1", "email": ""}).json()
        return r["token"], {"Authorization": "Bearer " + r["token"]}

    tokS, HS = reg("sec_student")
    # --- password change signs out old sessions
    check(c.get("/api/me", headers=HS).status_code == 200, "token works")
    check(
        c.post("/api/me/password", headers=HS, json={"old_password": "Goodpass1", "new_password": "Another99"}).status_code == 200,
        "password changed",
    )
    check(c.get("/api/me", headers=HS).status_code == 401, "OLD token stops working after a password change")
    newtok = c.post("/api/auth/login", json={"username": "sec_student", "password": "Another99"}).json()["token"]
    HS = {"Authorization": "Bearer " + newtok}
    check(c.get("/api/me", headers=HS).status_code == 200, "new login works")
    # recovery reset and admin reset also sign out
    uid_s = c.get("/api/me", headers=HS).json()["id"]
    c.put(f"/api/admin/users/{uid_s}/password", headers=H)
    check(c.get("/api/me", headers=HS).status_code == 401, "admin reset also signs the user out")

    # --- security headers
    h = c.get("/api/health").headers
    check(
        h["x-content-type-options"] == "nosniff"
        and h["x-frame-options"] == "DENY"
        and "default-src 'self'" in h["content-security-policy"],
        "security headers + CSP on normal responses",
    )
    check("camera=(self)" in h["permissions-policy"], "camera/mic allowed only for this site")
    check(
        "content-security-policy" not in c.get("/docs").headers and c.get("/docs").status_code == 200,
        "API docs page is excluded from the CSP",
    )
    check("strict-transport-security" in c.get("/api/health", headers={"x-forwarded-proto": "https"}).headers, "HSTS when behind https")

    # --- blank submissions do not count
    tokB, HB = reg("blank_user")
    qs = c.post("/api/interview/start", headers=HB, json={"role": "Python Developer", "n": 2}).json()["questions"]
    c.post("/api/interview/submit", headers=HB, json={"role": "Python Developer", "answers": [{"id": q["id"], "answer": ""} for q in qs]})
    check(
        readiness.compute(c.get("/api/me", headers=HB).json()["id"])["coverage"] == 0,
        "a blank interview submit does not count in readiness",
    )
    an = c.get("/api/admin/analytics", headers=H).json()
    check(all(r["role"] != "Python Developer" or r["attempts"] >= 1 for r in an["roles"]), "analytics still works")

    # --- faculty view
    bid = c.get("/api/me", headers=HB).json()["id"]
    check(c.get("/api/faculty/batch", headers=HB).status_code == 403, "a student cannot open the faculty view")
    check(c.put(f"/api/admin/users/{bid}/role", headers=H, json={"role": "faculty"}).status_code == 200, "admin can make a faculty account")
    batch = c.get("/api/faculty/batch", headers=HB).json()
    names = [r["username"] for r in batch["students"]]
    check("blank_user" not in names and "admin1" not in names and "ravi" in names, "faculty see students only (not admins or faculty)")
    check(
        set(batch["students"][0]) >= {"username", "interviews", "readiness", "inactive", "last_active"}
        and "email" not in batch["students"][0]
        and "answers" not in str(batch),
        "only progress numbers are shared (no e-mail, answers or resume text)",
    )
    check(
        batch["summary"]["total"] == len(names) and set(batch["summary"]["distribution"]) == {"0-39", "40-59", "60-79", "80-100"},
        "batch summary",
    )
    csvr = c.get("/api/faculty/batch.csv", headers=H)
    check(
        csvr.status_code == 200 and csvr.text.startswith("username,interviews") and "text/csv" in csvr.headers["content-type"],
        "CSV export for the admin too",
    )
    check(c.delete(f"/api/admin/users/{uid_s}", headers=HB).status_code == 403, "faculty cannot delete users")

    # --- ATS preview
    two_col = (
        "JANE DOE\njane@x.com    9876543210\n" + "\n".join(f"Python developer\tEducation B.Tech {i}\t2024 core subjects" for i in range(12))
    ).encode()
    a = c.post("/api/resume/analyze", headers=H, data={}, files={"file": ("r.txt", two_col, "text/plain")}).json()
    ap = a["ats_preview"]
    check(
        ap["excerpt"].startswith("JANE DOE") and ap["contact"]["email"] and ap["lines"] > 10,
        "ATS preview shows the extracted text and contact detection",
    )
    check(any("Section headings not found" in w for w in ap["warnings"]), "missing section warning")
    # real PDFs: a two-column page is detected from the word positions, a one-column page is not
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table
    from reportlab.lib.styles import getSampleStyleSheet

    st_ = getSampleStyleSheet()

    def make_pdf(two_col):
        bio = _io.BytesIO()
        doc = SimpleDocTemplate(bio, pagesize=A4)
        fl = []
        for i in range(14):
            if two_col:
                fl.append(
                    Table(
                        [
                            [
                                Paragraph(f"Skills list item {i} Python Flask", st_["BodyText"]),
                                Paragraph(f"Experience line {i} built things", st_["BodyText"]),
                            ]
                        ],
                        colWidths=[260, 260],
                    )
                )
            else:
                fl.append(Paragraph(f"Built the project number {i} using Python and Flask for the college team", st_["BodyText"]))
        doc.build(fl)
        return bio.getvalue()

    p2 = c.post("/api/resume/analyze", headers=H, data={}, files={"file": ("r.pdf", make_pdf(True), "application/pdf")}).json()[
        "ats_preview"
    ]
    p1 = c.post("/api/resume/analyze", headers=H, data={}, files={"file": ("r.pdf", make_pdf(False), "application/pdf")}).json()[
        "ats_preview"
    ]
    check(any("two-column" in w for w in p2["warnings"]), "PDF with two columns is flagged")
    check(not any("two-column" in w for w in p1["warnings"]), "PDF with one column is not flagged")
    good = c.post("/api/resume/analyze", headers=H, data={}, files={"file": ("r.txt", RESUME, "text/plain")}).json()["ats_preview"]
    check(
        "projects" in good["sections"] and "education" in good["sections"] and not any("two-column" in w for w in good["warnings"]),
        "a clean resume gets no layout warning",
    )

    # --- DOCX zip bomb
    buf = _io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * (60 * 1024 * 1024))
    bomb = c.post(
        "/api/resume/analyze",
        headers=H,
        data={},
        files={"file": ("r.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    check(bomb.status_code == 400 and len(buf.getvalue()) < 1_000_000, "a DOCX that unpacks to 60 MB is refused")

# --- rate limits that protect accounts
os.environ["RATE_LIMIT"] = "on"
ratelimit.LIMITERS["user"] = ratelimit.RateLimiter(10, 60)
ratelimit.LIMITERS["reset"] = ratelimit.RateLimiter(8, 900)
ratelimit.LIMITERS["auth"] = ratelimit.RateLimiter(120, 60)
with TestClient(app) as c:
    codes = [c.post("/api/auth/login", json={"username": "victim", "password": "x"}).status_code for _ in range(12)]
    check(codes[:10].count(429) == 0 and codes[10:] == [429, 429], f"one account: only 10 login attempts a minute ({codes})")
    check(
        c.post("/api/auth/login", json={"username": "another", "password": "x"}).status_code == 401,
        "other accounts on the same address are not blocked",
    )
    rc = [
        c.post("/api/auth/reset", json={"username": "victim", "recovery_code": "AAAA-AAAA-AAAA", "new_password": "Newpass22"}).status_code
        for _ in range(10)
    ]
    check(rc[:8] == [400] * 8 and rc[8:] == [429, 429], f"recovery code: 8 guesses per 15 minutes per account ({rc})")
os.environ["RATE_LIMIT"] = "off"
# the recovery-code limiter lives in auth, so the Streamlit app is protected too
os.environ["RATE_LIMIT"] = "on"
ratelimit.LIMITERS["reset"] = ratelimit.RateLimiter(3, 900)
from modules import auth as _auth

res_ = [_auth.reset_password_with_code("victim", "AAAA-AAAA-AAAA", "Newpass22")[1] for _ in range(5)]
check(
    res_[:3] == ["Username or recovery code is not correct."] * 3 and all("Too many" in x for x in res_[3:]),
    "recovery attempts are limited inside auth (Streamlit path too)",
)
os.environ["RATE_LIMIT"] = "off"
check(
    ratelimit.client_address({"x-forwarded-for": "6.6.6.6"}, "10.0.0.5") == "10.0.0.5",
    "X-Forwarded-For is ignored by default (it can be forged)",
)
os.environ["TRUST_PROXY"] = "1"
check(ratelimit.client_address({"x-forwarded-for": "6.6.6.6, 1.1.1.1"}, "10.0.0.5") == "6.6.6.6", "trusted only when TRUST_PROXY=1")
os.environ.pop("TRUST_PROXY")

# --- validation tool maths
spec = importlib.util.spec_from_file_location("sv", os.path.join(ROOT, "tools", "validation", "scorer_validation.py"))
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)
check(
    abs(sv.spearman([1, 2, 3, 4, 5], [10, 20, 30, 40, 50]) - 1) < 1e-9 and abs(sv.spearman([1, 2, 3], [3, 2, 1]) + 1) < 1e-9,
    "Spearman: perfect and reversed order",
)
check(sv.ranks([3, 1, 3, 2]) == [3.5, 1.0, 3.5, 2.0], "tied values share the average rank")
print(f"All {P} feature checks passed.")
