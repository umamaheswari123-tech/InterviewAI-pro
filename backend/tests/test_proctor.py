"""Tests for continuous integrity monitoring (frame analysis + integrity report).
Uses a real face photo bundled in tests/fixtures (NASA astronaut portrait, public domain), so no
extra package is needed.   Run from the project root:   python backend/tests/test_proctor.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

import cv2
import numpy as np

from modules import proctor

PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


def enc(img):
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


face = cv2.imread(os.path.join(ROOT, "tests", "fixtures", "face.jpg"))
check(face is not None, "fixture face photo loads")
check(proctor.PROCTOR_AVAILABLE, "OpenCV available")

# ---- frame analysis
r = proctor.analyze_frame(enc(face))
check(r["face_count"] == 1 and r["flags"] == [] and r["severity"] == "ok", "real face, centred -> no flags")
r = proctor.analyze_frame(enc(np.full((480, 640, 3), 128, np.uint8)))
check(r["flags"] == ["no_face"] and r["severity"] == "warning", "blank frame -> no_face")
r = proctor.analyze_frame(enc(np.hstack([face, face])))
check(r["flags"] == ["multiple_faces"] and r["severity"] == "error", "two faces -> multiple_faces")
canvas = np.full((512, 1300, 3), 90, np.uint8)
canvas[:, :512] = face
r = proctor.analyze_frame(enc(canvas))
check("face_off_center" in r["flags"], "face at far left -> face_off_center")
canvas = np.full((1500, 512, 3), 90, np.uint8)
canvas[988:, :] = face
r = proctor.analyze_frame(enc(canvas))
check("head_down" in r["flags"], "face low in frame -> head_down")
try:
    proctor.analyze_frame(b"not an image")
    check(False, "garbage bytes should raise")
except ValueError:
    check(True, "garbage bytes -> ValueError")

# ---- integrity summary
s = proctor.integrity_summary([], frames_checked=30, duration_s=90)
check(s["monitored"] and s["score"] == 100 and s["risk"] == "low" and s["incident_count"] == 0, "no events -> 100, low")
s = proctor.integrity_summary([], monitored=False)
check(s["monitored"] is False and s["score"] is None and s["risk"] == "not_monitored", "not monitored is reported as such")

ev = [{"type": "tab_switch", "t": 5}, {"type": "tab_switch", "t": 9}, {"type": "tab_switch", "t": 14}]
s = proctor.integrity_summary(ev, 40, 60)
check(s["counts"]["tab_switch"]["incidents"] == 1, "events within 10 s merge into one incident")
ev = [{"type": "tab_switch", "t": 5}, {"type": "tab_switch", "t": 60}]
s = proctor.integrity_summary(ev, 40, 120)
check(s["counts"]["tab_switch"]["incidents"] == 2 and s["score"] == 84, "far-apart events are separate incidents (100-16)")

ev = [{"type": "multiple_faces", "t": 10 * i} for i in range(0, 30)]
ev = [{"type": "multiple_faces", "t": 20 * i} for i in range(10)]
s = proctor.integrity_summary(ev, 50, 300)
check(s["score"] == 70, "one type is capped at 30 points")
ev = [{"type": k, "t": 20 * i} for i, k in enumerate(["multiple_faces", "tab_switch", "paste", "camera_stopped",
                                                         "no_face", "looking_away"] * 3)]
s = proctor.integrity_summary(ev, 50, 400)
check(s["risk"] in ("medium", "high") and s["score"] < 70, "many different incidents lower the score")

s = proctor.integrity_summary([{"type": "bogus", "t": 1}, {"type": "paste"}, "junk", None, {"type": "paste", "t": "x"}], 5, 20)
check(s["incident_count"] == 1 and s["counts"]["paste"]["incidents"] == 1, "unknown/garbage events ignored, valid kept")
s = proctor.integrity_summary([{"type": "no_face", "t": i * 20} for i in range(1000)], 10, 100)
check(s["flagged_frame_pct"] <= 100 and s["incident_count"] <= 600, "event list is bounded; percentage capped")
check("not proof of misconduct" in s["message"], "report carries the honesty disclaimer")

# ---- resume tips (same file keeps the new-feature tests together)
from modules.resume_tips import improvement_tips
good = ("Jane Doe jane@x.com +91 98765 43210 github.com/jane linkedin.com/in/jane\nEducation B.Tech CSE CGPA 8.1\n"
        "Skills Python SQL\nProjects\nBuilt a fake job detector with 94% accuracy on 18000 postings. "
        "Developed a REST API, deployed it and optimized latency by 30%. Implemented tests for 90% coverage.\n"
        "Internship at Acme\nCertifications NPTEL " + "word " * 250)
g = improvement_tips(good, ["docker"])
check(g["score"] >= 85, f"complete resume scores high ({g['score']})")
check(any("docker" in t["tip"] for t in g["tips"]), "missing JD skills are suggested")
b = improvement_tips("I am a student responsible for many things.")
check(b["score"] < 30 and any(t["level"] == "missing" for t in b["tips"]), "bare resume scores low with 'missing' tips")
check(b["tips"][0]["level"] == "missing", "most important tips come first")

print(f"All {PASSED} proctoring checks passed.")
