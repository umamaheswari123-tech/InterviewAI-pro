"""Hostile and unlucky situations: pathological text, junk files, many users at once. Nothing may hang or crash.
Run from the project folder:   python backend/tests/test_chaos.py"""

import os

os.environ["REQUIRE_EMAIL"] = "off"  # this file registers test users without email
import signal
import struct
import sys
import tempfile
import threading
import time
import zlib

os.environ["RATE_LIMIT"] = "off"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or ("sqlite:///" + os.path.join(tempfile.mkdtemp(), "chaos.db"))
if os.environ.get("TEST_DATABASE_URL"):  # run against a real PostgreSQL / MySQL: start from empty tables
    from modules import db as _db0

    _db0.metadata.drop_all(_db0.engine)
os.environ["JWT_SECRET"] = "chaos-secret-chaos-secret-chaos-secret"
from fastapi.testclient import TestClient

from api.main import app
from modules import interview_engine as ie
from modules.ats_preview import ats_preview
from modules.bullet_tips import bullet_tips
from modules.resume_parser import extract_skills, load_skill_taxonomy, normalize_text
from modules.resume_score import score_resume

P = 0


def check(c, m):
    global P
    assert c, "FAILED: " + m
    P += 1


class Slow(Exception):
    pass


def limited(seconds, fn, *a):
    """Run fn; fail the test if it takes longer than `seconds` (alarm on Linux/Mac, plain timing on Windows)."""
    if hasattr(signal, "SIGALRM"):

        def boom(*_):
            raise Slow()

        old = signal.signal(signal.SIGALRM, boom)
        signal.alarm(seconds)
    t = time.time()
    try:
        fn(*a)
    except Slow:
        return False
    finally:
        if hasattr(signal, "SIGALRM"):
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
    return (time.time() - t) <= seconds


sk, tax = load_skill_taxonomy()
QUESTION = {
    "id": "x",
    "role": "r",
    "type": "technical",
    "difficulty": "easy",
    "question": "What is a list?",
    "model_answer": "A list is mutable.",
    "keywords": ["list", "mutable"],
    "skills": [],
}
HOSTILE = {
    "200k digits": "1" * 200000,
    "dashes": "a-" * 100000,
    "dots": "." * 200000,
    "tabs": "\t" * 100000 + "x",
    "50k bullets": "- x\n" * 50000,
    "phone-like line": "+91 " + "9 " * 50000,
    "percent run": "5% " * 60000,
    "emails": "a@" * 50000,
    "unicode soup": "ఇ•●▪" * 50000 + " python ",
    "one huge line": "word " * 100000,
}
for name, raw in HOSTILE.items():
    text = normalize_text(raw)
    check(len(text) <= 60000 and max((len(x) for x in text.split("\n")), default=0) <= 1500, f"{name}: normalised to a safe size")
    for fn_name, fn in (
        ("skills", lambda t: extract_skills(t, sk)),
        ("score", lambda t: score_resume(t, [], None, tax)),
        ("bullets", bullet_tips),
        ("ats", lambda t: ats_preview(t, [])),
        ("answer", lambda t: ie.evaluate_answer(QUESTION, t[:20000])),
    ):
        check(limited(10, fn, raw[:60000]), f"{name} / {fn_name}: finishes in time even without normalising")

with TestClient(app, raise_server_exceptions=False) as c:
    tok = c.post("/api/auth/register", json={"username": "chaos1", "password": "Goodpass1", "confirm": "Goodpass1", "email": ""}).json()[
        "token"
    ]
    H = {"Authorization": "Bearer " + tok}

    def png_bomb(w, h):
        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

        comp = zlib.compressobj(9)
        row = b"\x00" * (w * 3 + 1)
        data = b"".join(comp.compress(row) for _ in range(h)) + comp.flush()
        return (
            b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", data) + chunk(b"IEND", b"")
        )

    bomb = png_bomb(16000, 16000)
    check(len(bomb) < 2_000_000, "the image bomb is small on disk")
    r = c.post("/api/proctor/frame", headers=H, files={"file": ("f.png", bomb, "image/png")})
    check(r.status_code == 400, f"a 16000x16000 image is refused ({r.status_code})")
    for name, blob, ok in (("random image bytes", os.urandom(50000), (400,)), ("12 MB junk", os.urandom(12 << 20), (413,))):
        check(
            c.post("/api/proctor/frame", headers=H, files={"file": ("f.jpg", blob, "image/jpeg")}).status_code in ok,
            f"camera frame: {name}",
        )
    for name, blob, ok in (
        ("random audio", os.urandom(40000), (200,)),
        ("empty audio", b"", (400,)),
        ("9 MB audio", os.urandom(9 << 20), (413,)),
    ):
        check(c.post("/api/voice/transcribe", headers=H, files={"file": ("a.wav", blob, "audio/wav")}).status_code in ok, f"voice: {name}")
    for name, blob, ok in (
        ("5 MB of digits", b"1" * 5_000_000, (200, 400)),
        ("5 MB of bullets", b"- word " * 700_000, (200,)),
        ("7 MB file", b"x" * 7_000_000, (413,)),
        ("fake PDF", b"%PDF-1.4 garbage", (400,)),
        ("null bytes", b"\x00" * 3000 + b"python sql git docker aws", (200, 400)),
        ("RTL and zero-width text", ("\u202e\u200b😀 Python \u0000 SQL " * 400).encode(), (200, 400)),
    ):
        t = time.time()
        r = c.post("/api/resume/analyze", headers=H, files={"file": ("r.pdf" if "PDF" in name else "r.txt", blob, "text/plain")})
        check(r.status_code in ok and time.time() - t < 20, f"resume upload: {name} ({r.status_code}, {time.time() - t:.1f}s)")

    # many users at the same moment on SQLite
    failures, lock = [], threading.Lock()

    def student(i):
        try:
            r = c.post("/api/auth/register", json={"username": f"stu{i:02d}", "password": "Goodpass1", "confirm": "Goodpass1", "email": ""})
            h = {"Authorization": "Bearer " + r.json()["token"]}
            for k in range(2):
                qs = c.post("/api/interview/start", headers=h, json={"role": "Python Developer", "n": 3}).json()["questions"]
                ans = "A list is a mutable ordered collection." if k else ""
                s = c.post(
                    "/api/interview/submit",
                    headers=h,
                    json={"role": "Python Developer", "answers": [{"id": q["id"], "answer": ans} for q in qs]},
                )
                a = c.get("/api/aptitude/questions?category=all&n=3", headers=h).json()
                ap = c.post("/api/aptitude/submit", headers=h, json={"category": "all", "answers": {q["id"]: 0 for q in a}})
                rv = c.post(
                    "/api/resume/analyze",
                    headers=h,
                    files={
                        "file": (
                            "r.txt",
                            b"JANE\njane@x.com 9876543210\nSKILLS\nPython SQL\n- Built an app with 95% accuracy",
                            "text/plain",
                        )
                    },
                )
                codes = [s.status_code, ap.status_code, rv.status_code] + [
                    c.get(p, headers=h).status_code for p in ("/api/readiness", "/api/revision", "/api/dashboard", "/api/resume/history")
                ]
                if any(x != 200 for x in codes):
                    raise RuntimeError(str(codes))
        except Exception as e:
            with lock:
                failures.append((i, repr(e)[:100]))

    threads = [threading.Thread(target=student, args=(i,)) for i in range(12)]
    t = time.time()
    [x.start() for x in threads]
    [x.join(120) for x in threads]
    check(not failures, f"12 users working at the same time: no failures {failures[:2]} ({time.time() - t:.0f}s)")
    fb = c.get("/api/faculty/batch", headers=H)
    check(
        fb.status_code == 200 and fb.json()["summary"]["total"] == 12,
        "the faculty view still works after the load and lists all 12 students",
    )
print(f"All {P} chaos checks passed.")
