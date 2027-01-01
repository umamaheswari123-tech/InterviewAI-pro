"""Crash-proofing tests: bad files, bad images, bad audio, odd text, damaged database, many users at once.
Rule checked everywhere: the code either works or raises ValueError with a readable message.
Anything else (KeyError, BadZipFile, cv2.error, ...) would crash a page, so it fails this test.
Run from the project root:   python backend/tests/test_robustness.py"""

import copy
import io
import os

os.environ["REQUIRE_EMAIL"] = "off"  # this file registers test users without email
os.environ.setdefault("RATE_LIMIT", "off")  # tests make many calls from one address
import sys
import tempfile
import threading
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(TMP, "robust.db")

import cv2
import numpy as np

from modules import auth, db, interview_engine, pdf_report, proctor, services, speech_analysis

PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


def ok_or_valueerror(name, fn):
    """fn may succeed or raise ValueError. Any other exception is a crash."""
    try:
        fn()
    except ValueError:
        pass
    except Exception as e:  # noqa: BLE001
        check(False, f"{name} raised {type(e).__name__}: {e}")
    check(True, name)


def pdf_bytes(pages, text):
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for i in range(pages):
        c.drawString(72, 720, f"{text} {i}")
        c.showPage()
    c.save()
    return buf.getvalue()


def wav(channels=1, width=2, rate=16000, frames=16000):
    buf = io.BytesIO()
    w = wave.open(buf, "wb")
    w.setnchannels(channels)
    w.setsampwidth(width)
    w.setframerate(rate)
    w.writeframes((b"\x01\x02\x03\x04"[: width * channels]) * frames)
    w.close()
    return buf.getvalue()


JD = "Need python sql docker"
RESUME_OK = b"Python developer with SQL and Flask experience. Built projects and deployed them. " * 3

# ------------------------------------------------------------- resume files
for name, data, fname in [
    ("empty pdf", b"", "r.pdf"),
    ("garbage pdf", b"%PDF-1.4 junk", "r.pdf"),
    ("garbage docx", b"nope", "r.docx"),
    ("exe upload", RESUME_OK, "r.exe"),
    ("no extension", RESUME_OK, "resume"),
    ("cp1252 txt", "Python é ñ".encode("cp1252") * 9, "r.txt"),
    ("digits only", b"1234567890 " * 10, "r.txt"),
    ("binary txt", bytes(range(256)) * 20, "r.txt"),
    ("scanned pdf (no text)", pdf_bytes(1, ""), "r.pdf"),
    ("300 pages", pdf_bytes(300, "python sql"), "big.pdf"),
    ("7 MB file", b"python sql " * 700_000, "big.txt"),
    ("null bytes", b"python\x00sql\x00 " * 20, "r.txt"),
]:
    ok_or_valueerror("resume: " + name, lambda d=data, f=fname: services.analyze_resume(io.BytesIO(d), f, JD))

for name, jd in [("empty JD", ""), ("symbols JD", "!!! ??? 123"), ("stopwords JD", "the and of"), ("huge JD", "python " * 100000)]:
    ok_or_valueerror("jd: " + name, lambda j=jd: services.analyze_resume(io.BytesIO(RESUME_OK), "r.txt", j))
out = services.analyze_resume(io.BytesIO(RESUME_OK), "r.txt", "python " * 100000)
check(out["result"]["final_score"] >= 0, "huge JD is truncated and still analysed")
# a 300-page PDF is cut to the first pages, so it is quick
check(
    len(services.analyze_resume(io.BytesIO(pdf_bytes(300, "python sql")), "b.pdf", JD)["result"]) > 0,
    "300-page pdf analysed from first pages only",
)

# ------------------------------------------------------------- answers
q = interview_engine.get_questions("Python Developer", "all", 1)[0]
for name, ans in [
    ("empty", ""),
    ("spaces", "  \n\t"),
    ("symbols", "???!!!"),
    ("emoji", "😀😀"),
    ("stopwords", "the and of"),
    ("telugu", "తెలుగు సమాధానం"),
    ("null byte", "a\x00b python"),
    ("None", None),
    ("huge", "python " * 50000),
]:
    r = interview_engine.evaluate_answer(q, ans)
    check(0 <= r["overall_score"] <= 100, "answer: " + name)
for name, sp in [
    ("empty dict", {}),
    ("missing keys", {"silent": False}),
    ("string", "x"),
    ("NaN", {k: float("nan") for k in interview_engine._SPEECH_KEYS}),
]:
    r = interview_engine.evaluate_answer(q, "A list is an ordered mutable collection in python", speech=sp)
    check(0 <= r["overall_score"] <= 100, "broken speech summary ignored: " + name)

# ------------------------------------------------------------- PDF reports
ev = [interview_engine.evaluate_answer(q, "A list is mutable and ordered")]
summary = interview_engine.summarize_session(ev)
for name, text in [
    ("telugu", "తెలుగు"),
    ("emoji", "😀 → ₹ “q” —"),
    ("markup", "<b>x & <i>y"),
    ("long word", "x" * 5000),
    ("ampersand", "R&D <script>"),
]:
    e = copy.deepcopy(ev)
    e[0]["question"] = text
    e[0]["feedback"] = [text]
    e[0]["matched_keywords"] = [text]
    check(pdf_report.generate_session_pdf("Role " + text, summary, e)[:4] == b"%PDF", "pdf with " + name)
check(pdf_report.generate_progress_pdf("u", [], [])[:4] == b"%PDF", "progress pdf with no data")

# ------------------------------------------------------------- camera images
enc = lambda a: cv2.imencode(".jpg", a)[1].tobytes()  # noqa: E731
good = enc(np.zeros((300, 300, 3), np.uint8))
for name, data in [
    ("empty", b""),
    ("junk", b"junk" * 100),
    ("truncated jpeg", good[:200]),
    ("1x1", enc(np.zeros((1, 1, 3), np.uint8))),
    ("gray png", cv2.imencode(".png", np.zeros((50, 50), np.uint8))[1].tobytes()),
    ("12000 x 12000", enc(np.zeros((12000, 12000, 3), np.uint8))),
    ("8 MB blob", b"\xff\xd8" + b"0" * 8_000_000),
]:
    ok_or_valueerror("frame: " + name, lambda d=data: proctor.analyze_frame(d))
    ok_or_valueerror("snapshot: " + name, lambda d=data: proctor.run_presence_check(d))
ok_or_valueerror("integrity: garbage events", lambda: proctor.integrity_summary([None, 5, "x", {"type": [1]}, {"t": "a"}], "x", "y"))

# ------------------------------------------------------------- audio
for name, data in [
    ("empty frames", wav(frames=0)),
    ("garbage", b"RIFFxxxx"),
    ("not wav", b"hello"),
    ("8-bit", wav(width=1)),
    ("24-bit", wav(width=3)),
    ("stereo", wav(channels=2)),
    ("3 hours", wav(rate=8000, frames=8000 * 3600 * 3 // 10)),
]:
    ok_or_valueerror("audio: " + name, lambda d=data: speech_analysis.analyze_audio(d))
try:
    speech_analysis.analyze_audio(wav(rate=8000, frames=8000 * 1000))
    check(False, "16 minute recording must be refused")
except ValueError:
    check(True, "16 minute recording refused with a message")

# ------------------------------------------------------------- database
db.init_db()
r1 = auth.register("uma_a", "Test@12345", "Test@12345", "a@x.com")
r2 = auth.register("uma_b", "Test@12345", "Test@12345", "b@x.com")
ua, ub = auth.login("uma_a", "Test@12345"), auth.login("uma_b", "Test@12345")
check(ua and ub, "two users can register and log in")

errors = []


def worker(user, n):
    try:
        for _ in range(n):
            db.add_session(user["id"], "Python Developer", {"avg_overall_score": 50}, [{"q": "x"}])
            db.add_aptitude_result(user["id"], "logical", 3, 5, {})
    except Exception as e:  # noqa: BLE001
        errors.append(repr(e))


threads = [threading.Thread(target=worker, args=(ua if i % 2 == 0 else ub, 15)) for i in range(8)]
for t in threads:
    t.start()
for t in threads:
    t.join()
check(not errors, f"8 threads writing at once: no 'database is locked' errors {errors[:1]}")
check(len(db.get_sessions(ua["id"])) == 60 and len(db.get_sessions(ub["id"])) == 60, "every concurrent write was stored (60 + 60)")
check(db.get_sessions(0) == [], "a user id with no data gets an empty list, not an error")

# long values must be refused with a message, not stored or crash a strict database (PostgreSQL / MySQL)
check(auth.register("longmail", "Test@12345", "Test@12345", "a" * 200 + "@x.com")[0] is None, "200-character email refused")
check(auth.register("longpass", "A1" * 200, "A1" * 200, "")[0] is None, "400-character password refused")
check(auth.validate_registration("normal_user", "Test@12345", "Test@12345", "a@b.com") is None, "normal registration still valid")

# damaged database file -> app recovers instead of dying
db.engine.dispose()
path = db.DATABASE_URL.replace("sqlite:///", "", 1)
with open(path, "wb") as f:
    f.write(b"this is not a sqlite file " * 100)
db.init_db()
check(len([n for n in os.listdir(os.path.dirname(path)) if ".corrupt-" in n]) == 1, "damaged database kept as a backup file")
check(db.get_user("uma_a") is None, "the new database starts empty after recovery")
auth.register("after_crash", "Test@12345", "Test@12345", "")
check(db.get_user("after_crash") is not None, "new users can register after recovery")

# ------------------------------------------------------------- API never leaks a traceback
from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app, raise_server_exceptions=False)
token = client.post("/api/auth/register", json={"username": "robust1", "password": "Test@12345", "confirm": "Test@12345", "email": ""})
token = client.post("/api/auth/login", json={"username": "robust1", "password": "Test@12345"}).json()["token"]
H = {"Authorization": "Bearer " + token}
r = client.post("/api/resume/analyze", headers=H, data={"jd_text": JD}, files={"file": ("r.pdf", b"%PDF-1.4 junk", "application/pdf")})
check(r.status_code == 400 and "could not be read" in r.json()["detail"], "API: corrupt PDF -> 400 with a clear message")
r = client.post("/api/resume/analyze", headers=H, data={"jd_text": JD}, files={"file": ("r.txt", b"x" * (7 * 1024 * 1024), "text/plain")})
check(r.status_code == 413, "API: 7 MB upload -> 413")
r = client.post("/api/proctor/frame", headers=H, files={"file": ("f.jpg", b"", "image/jpeg")})
check(r.status_code == 400, "API: empty frame -> 400 (empty upload)")
r = client.post("/api/interview/submit", headers=H, json={"role": "Python Developer", "answers": [{"id": "py01", "answer": "x" * 30000}]})
check(r.status_code == 422, "API: 30000-character answer refused")
for label, path, body in [
    ("200-character role on submit", "/api/interview/submit", {"role": "R" * 200, "answers": [{"id": "py01", "answer": "x"}]}),
    ("200-character role on start", "/api/interview/start", {"role": "R" * 200}),
    ("300-character aptitude category", "/api/aptitude/submit", {"category": "c" * 300, "answers": {}}),
]:
    check(client.post(path, headers=H, json=body).status_code == 422, "API: " + label + " refused (would break a strict database)")
r = client.get("/api/sessions/999999/report.pdf", headers=H)
check(r.status_code == 404, "API: unknown session -> 404")
check(client.get("/api/me").status_code in (401, 403), "API: no token -> 401/403")

# ------------------------------------------------------------- new features: hostile input
from modules import body_language

nan, inf = float("nan"), float("inf")
for name, samples in [
    ("NaN and inf", [{"frontal": True, "cx": nan, "cy": inf, "size": 0.3}] * 10),
    ("100000 samples", [{"frontal": True, "cx": 0.5, "cy": 0.4, "size": 0.3}] * 100000),
    ("out of range", [{"frontal": True, "cx": -5, "cy": 0.4, "size": 9}] * 10),
    ("not a list", "abc"),
    ("None", None),
]:
    check("available" in body_language.body_language_summary(samples), "body language: " + name)
services.timing_feedback(nan, inf, -1)  # must not raise
check(True, "timing with NaN and inf does not crash")
qid = services.find_question("py01")["id"]
for label, body, code in [
    ("more answers than the total", {"role": "Python Developer", "total": 2, "answers": [{"id": qid, "answer": "x"}] * 5}, 200),
    ("duplicate question ids", {"role": "Python Developer", "total": 5, "answers": [{"id": qid, "answer": "x"}] * 3}, 200),
    ("empty answer", {"role": "Python Developer", "total": 5, "answers": [{"id": qid, "answer": ""}]}, 200),
    (
        "20000-character answers x10",
        {"role": "Python Developer", "total": 10, "answers": [{"id": qid, "answer": "python " * 3000}] * 10},
        422,
    ),
    ("total of 99 questions", {"role": "Python Developer", "total": 99, "answers": []}, 422),
]:
    check(client.post("/api/adaptive/step", headers=H, json=body).status_code == code, "adaptive step: " + label)
check(
    client.post(
        "/api/interview/submit",
        headers=H,
        json={
            "role": "Python Developer",
            "answers": [{"id": qid, "answer": "x"}],
            "integrity": {"monitored": True, "events": [], "frames": [{"t": 1, "frontal": True}] * 401},
        },
    ).status_code
    == 422,
    "API: 401 camera samples refused",
)
check(
    client.post(
        "/api/interview/submit", headers=H, json={"role": "Python Developer", "answers": [{"id": qid, "answer": "x", "delay_s": -5}]}
    ).status_code
    == 422,
    "API: negative delay refused",
)
check(
    client.put("/api/preferences", headers=H, json={"feedback_detail": "x" * 500, "pace": "fast", "pressure_seconds": 60}).status_code
    == 422,
    "API: bad preference value refused",
)

print(f"All {PASSED} robustness checks passed.")
