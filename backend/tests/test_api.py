"""
Tests for the FastAPI backend (real app, real database, real modules).
Run from the project root:   python backend/tests/test_api.py
"""

import io
import os

os.environ["REQUIRE_EMAIL"] = "off"  # this file registers test users without email
os.environ.setdefault("RATE_LIMIT", "off")  # tests make many calls from one address
import sys
import tempfile
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or ("sqlite:///" + os.path.join(TMP, "api.db"))
os.environ["JWT_SECRET"] = "test-secret-for-api-tests-0123456789abcdef"
if os.environ.get("TEST_DATABASE_URL"):
    from modules import db as _db

    _db.metadata.drop_all(_db.engine)

import numpy as np
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from api.main import app

PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


def hdr(tok):
    return {"Authorization": f"Bearer {tok}"}


def wav_bytes(segments, rate=16000):
    parts = []
    for kind, secs in segments:
        n = int(rate * secs)
        t = np.arange(n) / rate
        parts.append(0.3 * np.sin(2 * np.pi * 200 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t)) if kind == "s" else np.zeros(n))
    x = np.concatenate(parts) + np.random.RandomState(0).randn(sum(int(rate * s) for _, s in segments)) * 0.002
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def resume_pdf():
    b = io.BytesIO()
    c = canvas.Canvas(b)
    y = 780
    for line in [
        "Uma N, Kavali",
        "B.Tech in Computer Science, Visvodaya Institute of Technology, 2023-2027, CGPA: 7.75",
        "Skills: Python, pandas, NLP, scikit-learn, Git",
        "Project: Fake Job Detection using NLP",
    ]:
        c.drawString(60, y, line)
        y -= 20
    c.save()
    return b.getvalue()


with TestClient(app) as client:
    check(client.get("/api/health").json() == {"status": "ok"}, "health endpoint")

    # ---------------- auth
    check(client.get("/api/me").status_code == 401, "protected route needs a token")
    r = client.post(
        "/api/auth/register", json={"username": "admin_uma", "password": "Secret123", "confirm": "Secret123", "email": "a@b.co"}
    )
    check(r.status_code == 200 and r.json()["user"]["role"] == "admin", "first user registers as admin")
    admin_tok = r.json()["token"]
    r = client.post("/api/auth/register", json={"username": "bob", "password": "weak", "confirm": "weak"})
    check(r.status_code == 400 and "8 characters" in r.json()["detail"], "weak password rejected")
    r = client.post("/api/auth/register", json={"username": "bob", "password": "Goodpass1", "confirm": "Goodpass1"})
    bob_tok = r.json()["token"]
    check(r.json()["user"]["role"] == "user", "second user is normal")
    check(
        client.post("/api/auth/register", json={"username": "BOB", "password": "Goodpass1", "confirm": "Goodpass1"}).status_code == 400,
        "duplicate username",
    )
    check(client.post("/api/auth/login", json={"username": "bob", "password": "nope"}).status_code == 401, "bad login 401")
    check(client.post("/api/auth/login", json={"username": "bob", "password": "Goodpass1"}).status_code == 200, "login works")
    check(client.get("/api/me", headers=hdr("garbage")).status_code == 401, "garbage token rejected")
    import jwt as pyjwt

    forged = pyjwt.encode({"sub": "admin_uma"}, "wrong-secret", algorithm="HS256")
    check(client.get("/api/me", headers=hdr(forged)).status_code == 401, "token signed with wrong secret rejected")
    check(client.get("/api/me", headers=hdr(bob_tok)).json()["username"] == "bob", "/api/me")
    # lockout after 5 failures (database-backed)
    client.post("/api/auth/register", json={"username": "carol", "password": "Goodpass1", "confirm": "Goodpass1"})
    codes = [client.post("/api/auth/login", json={"username": "carol", "password": "bad"}).status_code for _ in range(5)]
    r = client.post("/api/auth/login", json={"username": "carol", "password": "Goodpass1"})
    check(codes == [401] * 5 and r.status_code == 429, "account locks after 5 failed logins (even with the right password)")
    check(
        client.post("/api/me/password", headers=hdr(bob_tok), json={"old_password": "x", "new_password": "Newpass123"}).status_code == 400,
        "wrong old password",
    )
    check(
        client.post("/api/me/password", headers=hdr(bob_tok), json={"old_password": "Goodpass1", "new_password": "Newpass123"}).status_code
        == 200,
        "password changed",
    )
    check(client.get("/api/me", headers=hdr(bob_tok)).status_code == 401, "old token is rejected after the password change")
    relog = client.post("/api/auth/login", json={"username": "bob", "password": "Newpass123"})
    check(relog.status_code == 200, "new password works")
    bob_tok = relog.json()["token"]

    # ---------------- resume
    h = hdr(bob_tok)
    cats = client.get("/api/categories", headers=h).json()
    jd = [c for c in cats if c["name"] == "ML Engineer"][0]["jd_text"]
    r = client.post("/api/resume/analyze", headers=h, data={"jd_text": jd}, files={"file": ("resume.pdf", resume_pdf(), "application/pdf")})
    check(r.status_code == 200, f"resume analyze: {r.text[:200]}")
    res = r.json()
    check({"python", "pandas", "nlp", "scikit-learn"} <= set(res["result"]["matched_skills"]), "skills matched from real PDF")
    check(res["profile"]["cgpa"] == 7.75 and "B.Tech" in res["profile"]["degrees"], "education extracted")
    check(res["resources"] and "deep learning" in res["result"]["missing_skills"], "missing skills + resources")
    check(
        client.post(
            "/api/resume/analyze", headers=h, data={"jd_text": jd}, files={"file": ("x.exe", b"abc", "application/octet-stream")}
        ).status_code
        == 400,
        "bad file type 400",
    )
    # job description, role and domain are all optional: the resume score needs none of them
    r0 = client.post("/api/resume/analyze", headers=h, data={"jd_text": "  "}, files={"file": ("r.pdf", resume_pdf(), "application/pdf")})
    check(
        r0.status_code == 200 and r0.json()["result"] is None and r0.json()["target"] is None,
        "no job information: 200 with resume score only",
    )
    sc = r0.json()["resume_score"]
    check(
        0 <= sc["score"] <= 100 and sc["grade"] and len(sc["categories"]) == 6 and all(c["checks"] for c in sc["categories"]),
        "resume score has 6 explained categories",
    )
    check(r0.json()["suggested_roles"] and r0.json()["suggested_roles"][0]["match"] >= 20, "roles that fit the resume are suggested")
    rr = client.post(
        "/api/resume/analyze", headers=h, data={"role": "ML Engineer"}, files={"file": ("r.pdf", resume_pdf(), "application/pdf")}
    )
    check(
        rr.status_code == 200 and rr.json()["target"]["source"] == "job role" and rr.json()["result"]["final_score"] > 40,
        "role alone is enough for a job match",
    )
    rd = client.post(
        "/api/resume/analyze",
        headers=h,
        data={"domain": "AI & Machine Learning"},
        files={"file": ("r.pdf", resume_pdf(), "application/pdf")},
    )
    check(
        rd.status_code == 200 and rd.json()["target"]["source"] == "job domain" and rd.json()["result"]["matched_skills"],
        "domain alone is enough for a job match",
    )
    rj = client.post(
        "/api/resume/analyze",
        headers=h,
        data={"jd_text": jd, "role": "ML Engineer", "domain": "Cloud & DevOps"},
        files={"file": ("r.pdf", resume_pdf(), "application/pdf")},
    )
    check(rj.json()["target"]["source"] == "job description", "a pasted job description wins over role and domain")

    # ---------------- interview (resume-targeted), answers never leak before submit
    r = client.post(
        "/api/interview/start",
        headers=h,
        json={
            "role": "ML Engineer",
            "num_questions": 3,
            "use_resume": True,
            "matched_skills": res["result"]["matched_skills"],
            "missing_skills": res["result"]["missing_skills"],
        },
    )
    check(r.status_code == 200 and len(r.json()["questions"]) == 3 and r.json()["targeted"] >= 1, "interview starts, targeted")
    check(res["resume_tips"]["score"] >= 0 and res["resume_tips"]["tips"], "resume analysis returns improvement tips")
    check(res["level"] in ("fresher", "experienced") and res["level_reason"], "resume analysis returns an experience level with a reason")
    r2 = client.post(
        "/api/interview/start",
        headers=h,
        json={
            "role": "ML Engineer",
            "num_questions": 3,
            "use_resume": True,
            "matched_skills": res["result"]["matched_skills"],
            "missing_skills": res["result"]["missing_skills"],
            "level": res["level"],
        },
    )
    check(r2.status_code == 200 and len(r2.json()["questions"]) == 3, "interview starts with the detected level")
    check(
        client.post("/api/interview/start", headers=h, json={"role": "ML Engineer", "level": "wizard"}).status_code == 422,
        "unknown level refused",
    )
    qs = r.json()["questions"]
    check(all("model_answer" not in q and "keywords" not in q for q in qs), "model answers hidden before submission")
    from modules.services import find_question

    answers = [{"id": q["id"], "answer": find_question(q["id"])["model_answer"]} for q in qs]
    answers[0]["speech"] = {
        "duration_s": 20,
        "speaking_s": 16,
        "pause_ratio": 0.2,
        "pause_count": 1,
        "long_pause_count": 0,
        "longest_pause_s": 0.9,
        "mean_volume_db": -20,
        "volume_variation_db": 5,
        "silent": False,
    }
    r = client.post("/api/interview/submit", headers=h, json={"role": "ML Engineer", "answers": answers, "missing_skills": ["docker"]})
    check(r.status_code == 200, f"submit: {r.text[:200]}")
    out = r.json()
    check(out["summary"]["avg_overall_score"] > 80, "model answers score high via API")
    check(
        "communication_score" in out["evaluations"][0] and out["summary"]["voice_answers"] == 1, "voice answer gets a communication score"
    )
    check(out["model_answers"] and out["practice_topics"], "model answers + practice topics returned after submit")
    check("integrity" not in out["summary"], "no integrity block when the client sent none")
    sid = out["session_id"]
    integ_body = {
        "monitored": True,
        "frames_checked": 24,
        "duration_s": 130.5,
        "events": [
            {"type": "tab_switch", "t": 12},
            {"type": "paste", "t": 40},
            {"type": "no_face", "t": 70},
            {"type": "no_face", "t": 74},
            {"type": "made_up", "t": 5},
        ],
    }
    r = client.post("/api/interview/submit", headers=h, json={"role": "ML Engineer", "answers": answers[:1], "integrity": integ_body})
    ig = r.json()["summary"]["integrity"] if r.status_code == 200 else {}
    check(
        r.status_code == 200 and ig["monitored"] and ig["incident_count"] == 3 and ig["score"] == 80,
        f"integrity events summarised server-side (unknown type ignored): {r.text[:200]}",
    )
    isid = r.json()["session_id"]
    pdf = client.get(f"/api/sessions/{isid}/report.pdf", headers=h)
    check(pdf.status_code == 200 and pdf.content[:4] == b"%PDF", "session PDF with integrity section renders")
    r = client.post(
        "/api/interview/submit", headers=h, json={"role": "ML Engineer", "answers": answers[:1], "integrity": {"monitored": False}}
    )
    check(r.json()["summary"]["integrity"]["risk"] == "not_monitored", "monitored=false is stored as not_monitored")
    check(
        client.post(
            "/api/interview/submit",
            headers=h,
            json={"role": "ML Engineer", "answers": answers[:1], "integrity": {"events": [{"type": "paste", "t": 1}] * 601}},
        ).status_code
        == 422,
        "more than 600 events rejected",
    )
    check(
        client.post("/api/interview/submit", headers=h, json={"role": "x", "answers": [{"id": "nope", "answer": "a"}]}).status_code == 400,
        "unknown question id 400",
    )
    check(client.post("/api/interview/submit", headers=h, json={"role": "x", "answers": []}).status_code == 400, "empty submission 400")
    check(client.post("/api/interview/start", headers=h, json={"role": "Nope"}).status_code == 404, "unknown role 404")

    # PDFs
    r = client.get(f"/api/sessions/{sid}/report.pdf", headers=h)
    check(r.status_code == 200 and r.content[:4] == b"%PDF", "session PDF")
    check(
        client.get(f"/api/sessions/{sid}/report.pdf", headers=hdr(admin_tok)).status_code == 404,
        "another user cannot download my session report",
    )
    r = client.get("/api/report/progress.pdf", headers=h)
    check(r.status_code == 200 and r.content[:4] == b"%PDF", "progress PDF")

    # ---------------- aptitude
    r = client.get("/api/aptitude/questions?category=logical&n=5", headers=h)
    aq = r.json()
    check(len(aq) == 5 and all("answer_index" not in q and "explanation" not in q for q in aq), "aptitude questions hide answers")
    import json

    bank = {q["id"]: q for q in json.load(open("data/aptitude_bank.json"))}
    r = client.post(
        "/api/aptitude/submit", headers=h, json={"category": "logical", "answers": {q["id"]: bank[q["id"]]["answer_index"] for q in aq}}
    )
    check(r.status_code == 200 and r.json()["score"] == 5, "aptitude graded 5/5")
    check(client.get("/api/aptitude/questions?category=zzz", headers=h).status_code == 400, "bad aptitude category")

    # ---------------- coding
    probs = client.get("/api/coding/problems", headers=h).json()
    check(len(probs) == 16 and all("tests" not in p for p in probs), "coding problems listed without tests")
    r = client.post(
        "/api/coding/submit", headers=h, json={"problem_id": "C01", "code": "def reverse_string(s):\n    return s[::-1]\n", "save": True}
    )
    check(r.json()["passed"] == 4 and r.json()["ok"], "coding solution graded 4/4")
    r = client.post("/api/coding/submit", headers=h, json={"problem_id": "C01", "code": "import os\n"})
    check(r.json()["ok"] is False and "not allowed" in r.json()["error"], "forbidden import blocked via API")
    check(client.post("/api/coding/submit", headers=h, json={"problem_id": "ZZ", "code": "x"}).status_code == 404, "unknown problem")

    # ---------------- camera + voice
    caps = client.get("/api/capabilities", headers=h).json()
    check(caps["code_execution"] is True and isinstance(caps["camera_check"], bool), "capabilities")
    check(caps["camera_check"] is True, "camera analysis is available (OpenCV with Haar cascades installed)")
    if True:
        import cv2

        face_jpg = open(os.path.join(ROOT, "tests", "fixtures", "face.jpg"), "rb").read()
        r = client.post("/api/proctor/frame", headers=h, files={"file": ("f.jpg", face_jpg, "image/jpeg")})
        check(r.status_code == 200 and r.json()["flags"] == [] and r.json()["face_count"] == 1, "frame with one face -> no flags")
        two = cv2.imencode(".jpg", np.hstack([cv2.imread(os.path.join(ROOT, "tests", "fixtures", "face.jpg"))] * 2))[1].tobytes()
        r = client.post("/api/proctor/frame", headers=h, files={"file": ("f.jpg", two, "image/jpeg")})
        check(r.json()["flags"] == ["multiple_faces"] and r.json()["severity"] == "error", "frame with two faces -> multiple_faces")
        check(
            client.post("/api/proctor/frame", headers=h, files={"file": ("f.jpg", b"junk", "image/jpeg")}).status_code == 400,
            "bad frame 400",
        )
        check(
            client.post("/api/proctor/frame", files={"file": ("f.jpg", face_jpg, "image/jpeg")}).status_code in (401, 403),
            "frame endpoint needs login",
        )
        blank = cv2.imencode(".jpg", np.full((300, 300, 3), 190, np.uint8))[1].tobytes()
        r = client.post("/api/proctor/check", headers=h, files={"file": ("s.jpg", blank, "image/jpeg")})
        check(r.status_code == 200 and r.json()["severity"] == "warning", "blank snapshot -> warning (no face)")
        check(
            client.post("/api/proctor/check", headers=h, files={"file": ("s.jpg", b"notimg", "image/jpeg")}).status_code == 400,
            "bad image 400",
        )
    r = client.post("/api/voice/transcribe", headers=h, files={"file": ("a.wav", wav_bytes([("s", 2), ("n", 2.4), ("s", 2)]), "audio/wav")})
    check(r.status_code == 200 and r.json()["speech"]["long_pause_count"] == 1, "voice endpoint measures delivery (pause found)")
    r = client.post("/api/voice/transcribe", headers=h, files={"file": ("a.wav", b"junk", "audio/wav")})
    check(r.status_code == 200 and r.json()["speech"] is None and r.json()["error"], "junk audio handled gracefully")

    # ---------------- dashboard + isolation
    d = client.get("/api/dashboard", headers=h).json()
    check(len(d["sessions"]) == 3 and len(d["aptitude"]) == 2 and d["dimension_averages"], "dashboard has bob's data")
    check(client.get("/api/dashboard", headers=hdr(admin_tok)).json()["sessions"] == [], "admin sees none of bob's sessions")

    # ---------------- admin
    check(client.get("/api/admin/stats", headers=h).status_code == 403, "normal user blocked from admin API")
    A = hdr(admin_tok)
    st = client.get("/api/admin/stats", headers=A).json()
    check(st["users"] == 3 and st["sessions"] == 3 and st["coding_attempts"] == 1, "admin stats")
    users = client.get("/api/admin/users", headers=A).json()
    check(all("password_hash" not in u for u in users), "password hashes never exposed")
    bob_id = [u for u in users if u["username"] == "bob"][0]["id"]
    admin_id = [u for u in users if u["username"] == "admin_uma"][0]["id"]
    check(client.put(f"/api/admin/users/{admin_id}/role", headers=A, json={"role": "user"}).status_code == 400, "cannot demote self")
    check(client.put(f"/api/admin/users/{bob_id}/role", headers=A, json={"role": "admin"}).status_code == 200, "promote user")
    check(client.put(f"/api/admin/users/{bob_id}/role", headers=A, json={"role": "root"}).status_code == 422, "invalid role rejected")
    client.put(f"/api/admin/users/{bob_id}/role", headers=A, json={"role": "user"})

    q = {
        "role": "QA Tester",
        "type": "technical",
        "difficulty": "easy",
        "question": "What is a test case?",
        "model_answer": "A test case defines inputs, steps and expected results to verify behaviour.",
        "keywords": ["inputs", "expected results"],
    }
    check(client.post("/api/admin/questions", headers=A, json=q).status_code == 200, "admin adds question")
    check(client.post("/api/admin/questions", headers=A, json={**q, "keywords": [" "]}).status_code == 400, "keywords required")
    qid = client.get("/api/admin/questions", headers=A).json()[0]["id"]
    check(client.put(f"/api/admin/questions/{qid}", headers=A, json={**q, "difficulty": "hard"}).status_code == 200, "admin edits question")
    check(client.get("/api/admin/questions", headers=A).json()[0]["difficulty"] == "hard", "edit persisted")
    check("QA Tester" in client.get("/api/roles", headers=h).json(), "new role visible to candidates")
    r = client.post("/api/interview/start", headers=h, json={"role": "QA Tester"})
    check(r.json()["questions"][0]["id"] == f"custom_{qid}", "custom question served in interviews")
    client.put(f"/api/admin/questions/{qid}/active?active=false", headers=A)
    check(client.post("/api/interview/start", headers=h, json={"role": "QA Tester"}).status_code == 404, "deactivated question hidden")
    check(client.delete(f"/api/admin/questions/{qid}", headers=A).status_code == 200, "question deleted")

    check(
        client.post("/api/admin/categories", headers=A, json={"name": "Backend Dev", "jd_text": "Python, SQL"}).status_code == 200,
        "category added",
    )
    check(
        client.post("/api/admin/categories", headers=A, json={"name": "Backend Dev", "jd_text": "x"}).status_code == 409,
        "duplicate category 409",
    )
    cid = [c for c in client.get("/api/categories", headers=h).json() if c["name"] == "Backend Dev"][0]["id"]
    check(client.delete(f"/api/admin/categories/{cid}", headers=A).status_code == 200, "category deleted")

    # ---------------- account deletion
    check(client.delete(f"/api/admin/users/{admin_id}", headers=A).status_code == 400, "admin cannot delete self via admin API")
    check(client.delete("/api/me", headers=A).status_code == 400, "sole admin cannot delete account")
    check(
        client.delete("/api/me/history", headers=h).status_code == 200 and client.get("/api/dashboard", headers=h).json()["sessions"] == [],
        "delete my history",
    )
    check(client.delete("/api/me", headers=h).status_code == 200, "delete my account")
    check(client.get("/api/me", headers=h).status_code == 401, "deleted account's token no longer works")

print(f"All {PASSED} API checks passed.")
