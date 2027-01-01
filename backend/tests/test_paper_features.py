"""Tests for the features taken from the base paper: answer tone/coherence/STAR, voice pitch, body language,
adaptive difficulty, company profiles, learning path, response timing, preferences, supervised quality model.
Run from the project root:   python backend/tests/test_paper_features.py"""

import io
import os

os.environ["REQUIRE_EMAIL"] = "off"  # this file registers test users without email
os.environ.setdefault("RATE_LIMIT", "off")  # tests make many calls from one address
import random
import sys
import tempfile
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ.setdefault("DATABASE_URL", "sqlite:///" + os.path.join(tempfile.mkdtemp(), "paper.db"))

import cv2
import numpy as np

from modules import (
    adaptive,
    body_language,
    company_profiles,
    db,
    interview_engine as ie,
    nlp_insights as ni,
    proctor,
    quality_model as qm,
    services,
    speech_analysis as sa,
)

PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


db.init_db()
if db.engine.dialect.name != "sqlite":  # a shared test database: start clean
    db.metadata.drop_all(db.engine)
    db.init_db()

# ------------------------------------------------------------ sentiment, coherence, fillers
check(ni.sentiment("I hate this, it was a terrible failure and I could not do it")["label"] == "negative", "negative tone detected")
check(ni.sentiment("I built a reliable system and learned a lot, the result was great")["label"] == "positive", "positive tone detected")
check(ni.sentiment("I am not happy and not confident")["label"] == "negative", "negation flips a positive word")
check(ni.sentiment("")["label"] == "neutral", "empty text is neutral")
good = (
    "A list is mutable because you can change its items. For example I used lists in my project to store marks. "
    "However tuples are immutable, so they are safer as dictionary keys. As a result I choose the type by need."
)
bad = "Python. Banana yellow. Router is a device. Cricket match tomorrow. Mountains are high."
check(ni.coherence(good)["score"] > ni.coherence(bad)["score"] + 25, "connected answer scores higher than unrelated sentences")
check(ni.coherence("Yes.")["label"] == "too short to judge", "one short sentence cannot be judged")
f = ni.fillers("Um I think like basically um it is, you know, um good")
check(f["total"] >= 4 and "um" in f["found"], "filler words counted")
ins = ni.answer_insights("um like basically um you know it is um like basically fine so um yes " * 2)
check(any("filler" in t.lower() for t in ins["tips"]), "many fillers produce a tip")
q = ie._load_bank()[0]
ev = ie.evaluate_answer(q, q["model_answer"])
check(set(ev["insights"]) >= {"sentiment", "coherence", "fillers"}, "every evaluation carries insights")
check(ev["overall_score"] >= 80, "insights do not change the calibrated score")

# ------------------------------------------------------------ behavioral: STAR and emotional intelligence
star_good = (
    "The situation was that our team project was behind schedule. My task was to deliver the backend. I decided to split the work, "
    "I listened to my teammates and I built the API first. As a result we finished on time and I learned to plan better."
)
star_bad = "I am a hard worker and I like challenges and I always try my best."
sg, sb = ni.star_analysis(star_good), ni.star_analysis(star_bad)
check(sg["covered"] == 4 and sg["label"] == "complete STAR structure", "complete STAR answer recognised")
check(sb["covered"] <= 1 and sb["missing"], "vague answer is missing STAR parts")
check(
    ni.emotional_intelligence(star_good)["counts"]["empathy"] >= 1
    and ni.emotional_intelligence(star_good)["counts"]["self_awareness"] >= 1,
    "empathy and self-awareness cues found",
)
beh = [x for x in ie._load_bank() if x["type"] == "behavioral"]
check(
    all(ie.evaluate_answer(b, b["model_answer"])["insights"]["star"]["covered"] >= 3 for b in beh),
    "every behavioral model answer shows 3+ STAR parts",
)
vb = ie.evaluate_answer(beh[0], star_bad + " " + star_bad)
check(any("STAR" in x for x in vb["feedback"]) and "star" in vb["insights"], "weak behavioral answer gets STAR feedback")
tech = [x for x in ie._load_bank() if x["type"] == "technical"][0]
check("star" not in ie.evaluate_answer(tech, tech["model_answer"])["insights"], "technical answers get no STAR analysis")

# ------------------------------------------------------------ supervised quality model
mdl = qm.load_model()
check(mdl is not None and mdl["features"] == qm.FEATURES and len(mdl["coef"]) == len(qm.FEATURES), "trained model file loads")
check(
    mdl["metrics"]["cv_accuracy"] >= 0.9 and mdl["metrics"]["samples"] >= 400,
    "model metrics are stored (cross-validated, grouped by question)",
)
bank_all = ie._load_bank()
strong_p = [ie.evaluate_answer(x, x["model_answer"])["ml_quality"]["probability"] for x in bank_all]
weak_p = [
    ie.evaluate_answer(x, "It depends on the situation. I would try my best and learn more about it.")["ml_quality"]["probability"]
    for x in bank_all
]
check(sum(p >= 50 for p in strong_p) / len(strong_p) >= 0.95, "model rates the model answers as strong")
check(sum(p < 50 for p in weak_p) / len(weak_p) >= 0.95, "model rates a vague answer as weak")
check(
    ie.evaluate_answer(bank_all[0], bank_all[40]["model_answer"])["ml_quality"]["label"] == "weak",
    "an answer to a different question is weak",
)
check(
    qm.predict_quality(
        {"relevance_score": 50}, model={"features": qm.FEATURES, "mean": [0] * 8, "scale": [1] * 8, "coef": [0] * 8, "intercept": 0}
    )["probability"]
    == 50.0,
    "prediction works with a minimal evaluation dict",
)
check(qm.load_model(os.path.join(ROOT, "nonexistent.json")) is None, "missing model file -> None, no crash")
import importlib.util as _iu

_spec = _iu.spec_from_file_location("train_quality_model", os.path.join(ROOT, "tools", "train_quality_model.py"))
_mod = _iu.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
tmp_model = os.path.join(tempfile.mkdtemp(), "m.json")
retrained = _mod.main(out_path=tmp_model, quiet=True)
check(os.path.exists(tmp_model) and retrained["metrics"]["cv_accuracy"] >= 0.9, "training tool runs end to end and reproduces the metrics")

# ------------------------------------------------------------ voice pitch
rate = 16000


def wav_bytes(sig):
    b = io.BytesIO()
    w = wave.open(b, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes((np.clip(sig, -1, 1) * 20000).astype("<i2").tobytes())
    w.close()
    return b.getvalue()


def speechlike(freq_fn, secs=6):
    t = np.arange(rate * secs) / rate
    sig = 0.4 * np.sin(2 * np.pi * np.cumsum(freq_fn(t)) / rate)
    env = np.minimum(1, (t % 1.4) * 30) * ((t % 1.4) < 1.0)
    return sig * env * (0.8 + 0.2 * np.sin(2 * np.pi * 3 * t))


mono = sa.analyze_audio(wav_bytes(speechlike(lambda t: np.full_like(t, 150.0))))
check(mono["tone_label"] == "monotone" and 140 < mono["pitch_mean_hz"] < 160, f"flat 150 Hz voice is monotone ({mono['pitch_mean_hz']} Hz)")
varied = sa.analyze_audio(wav_bytes(speechlike(lambda t: np.where((t % 1.4) < 0.5, 115.0, 185.0) + 25 * np.sin(2 * np.pi * 1.2 * t))))
check(varied["pitch_variation_st"] > mono["pitch_variation_st"] + 2 and varied["tone_label"] != "monotone", "moving pitch is not monotone")
check(any("monotone" in t for t in sa.communication_report(mono, 40)["feedback"]), "monotone voice gives feedback")
noise = sa.analyze_audio(wav_bytes(np.random.default_rng(1).normal(0, 0.2, rate * 3)))
check(noise["tone_label"] in ("not measured", "natural", "monotone", "very varied"), "noise audio analysed without error")

# ------------------------------------------------------------ frame metrics and body language
face = cv2.imread(os.path.join(ROOT, "tests", "fixtures", "face.jpg"))
m = proctor.analyze_frame(cv2.imencode(".jpg", face)[1].tobytes())["metrics"]
check(
    m["frontal"] is True and 0 < m["cx"] < 1 and 0 < m["cy"] < 1 and 0 < m["size"] < 1 and isinstance(m["smile"], bool),
    "frame metrics for a real face",
)
check(
    proctor.analyze_frame(cv2.imencode(".jpg", np.full((300, 300, 3), 128, np.uint8))[1].tobytes())["metrics"] == {"frontal": None},
    "no face -> frontal None",
)
steady = [{"t": i * 5, "frontal": True, "cx": 0.5, "cy": 0.4, "size": 0.3, "smile": i % 4 == 0} for i in range(30)]
rng = random.Random(3)
fidget = [
    {"t": i * 5, "frontal": True, "cx": rng.uniform(0.2, 0.8), "cy": rng.uniform(0.2, 0.75), "size": rng.uniform(0.15, 0.5), "smile": False}
    for i in range(30)
]
away = [{"t": i * 5, "frontal": False if i % 2 else None} for i in range(30)]
bs, bf, ba = (body_language.body_language_summary(x) for x in (steady, fidget, away))
check(
    bs["available"] and bs["eye_contact_pct"] == 100.0 and bs["posture_label"] == "steady" and bs["movement_label"] == "calm",
    "steady candidate: full screen contact, steady, calm",
)
check(bs["non_verbal_score"] > bf["non_verbal_score"] + 25, "fidgeting candidate scores clearly lower")
check(bf["posture_label"] in ("unsteady", "mostly steady") and bf["movement_label"] == "restless", "fidgeting is reported")
check(ba["eye_contact_pct"] == 0.0 and ba["non_verbal_score"] < 15, "turned away or absent candidate has no screen contact")
check(body_language.body_language_summary(steady[:3])["available"] is False, "too few samples -> clear message")
check(body_language.body_language_summary([None, "x", {"frontal": "maybe"}] * 5)["available"] is False, "garbage samples ignored")
check(0.0 <= bs["smile_pct"] <= 100.0 and bs["tips"] and "note" in bs, "report has smile %, tips and the honesty note")

# ------------------------------------------------------------ adaptive difficulty
check(
    adaptive.update_ability(0.0, "hard", 95) > adaptive.update_ability(0.0, "easy", 95),
    "a strong answer to a hard question raises ability more",
)
check(
    adaptive.update_ability(0.0, "easy", 10) < adaptive.update_ability(0.0, "hard", 10),
    "a weak answer to an easy question lowers ability more",
)
check(-2.0 <= adaptive.update_ability(1.99, "hard", 100) <= 2.0, "ability stays within limits")
check(
    adaptive.update_ability(0.0, "medium", 100, k=adaptive.PACE_K["fast"])
    > adaptive.update_ability(0.0, "medium", 100, k=adaptive.PACE_K["gentle"]),
    "a faster learning pace moves the level more",
)
check(adaptive.start_theta("fresher") < adaptive.start_theta("experienced"), "experienced candidates start higher")
check(adaptive.start_theta(None, 85) > adaptive.start_theta(None, 40), "past average sets the starting level")
pool = [x for x in ie._load_bank() if x["role"] == "Python Developer"]
ev_fn = lambda qq, a, s: ie.evaluate_answer(qq, a, s)  # noqa: E731


def run(answer_for, pace="standard"):
    answers, diffs = [], []
    rng_ = random.Random(5)
    step = adaptive.adaptive_step(pool, answers, 6, ev_fn, services.find_question, rng=rng_, pace=pace)
    while not step["finished"]:
        qq = services.find_question(step["next_question"]["id"])
        diffs.append(qq["difficulty"])
        answers.append({"id": qq["id"], "answer": answer_for(qq)})
        step = adaptive.adaptive_step(pool, answers, 6, ev_fn, services.find_question, rng=rng_, pace=pace)
    return step, diffs, answers


strong, sd, sa_ = run(lambda qq: qq["model_answer"])
weak, wd, _ = run(lambda qq: "I do not know")
order = {"easy": 0, "medium": 1, "hard": 2}
check(strong["theta"] > weak["theta"] + 1.0 and strong["level"] != weak["level"], "strong and weak candidates end at different levels")
check(sum(order[d] for d in sd) > sum(order[d] for d in wd), "strong candidate was asked harder questions than the weak one")
check(len(set(x["id"] for x in strong["trail"])) == 6, "no question is repeated")
check(any(services.find_question(a["id"])["type"] == "behavioral" for a in sa_), "a behavioral question is mixed in for a strong candidate")
check(
    len(strong["evaluations"]) == 6 and strong["next_question"] is None and "complete" in strong["reason"],
    "interview finishes after the requested number of questions",
)
fast, _, _ = run(lambda qq: qq["model_answer"], pace="fast")
gentle, _, _ = run(lambda qq: qq["model_answer"], pace="gentle")
check(fast["theta"] > gentle["theta"], "fast pace reaches a higher level than gentle pace for the same answers")

# ------------------------------------------------------------ company profiles
check(len(company_profiles.list_profiles()) == 9, "four company types and five named companies")
check(sum(1 for p in company_profiles.list_profiles() if p["kind"] == "company") == 5, "five named companies")
check(
    all(p["tips"] and p["rounds"] and p["focus_skills"] for p in company_profiles.ALL.values()),
    "each profile has rounds, focus skills and tips",
)
check(
    all(len(c["sources"]) >= 2 and all(s["url"].startswith("https://") for s in c["sources"]) for c in company_profiles.COMPANIES.values()),
    "each named company lists its sources",
)
check("not from an official" in company_profiles.get_profile("tcs")["note"], "named companies carry the verification note")
data_ai, _ = services.build_interview_questions("ML Engineer", "all", 4, "all", company_type="data_ai")
check(len(data_ai) == 4, "company type still returns the requested number of questions")
ml_pool = [x for x in ie._load_bank() if x["role"] == "ML Engineer"]
w = company_profiles.focus_weights("data_ai")
hits = lambda qs: sum(sum(1 for s in qq["skills"] if s in w) for qq in qs)  # noqa: E731
check(
    hits(data_ai) >= sum(hits(random.sample(ml_pool, 4)) for _ in range(40)) / 40, "company focus skills are favoured over random selection"
)
check(company_profiles.get_profile("nonsense") is None and company_profiles.focus_weights("") == {}, "unknown company is ignored")

# ------------------------------------------------------------ timing feedback and preferences
check(services.timing_feedback(None, None, None) is None, "no timing measured -> nothing added")
slow = services.timing_feedback(35, 150, 120)
check(len(slow["feedback"]) == 2 and "35 seconds" in slow["feedback"][0], "long delay and exceeded limit both reported")
check("Good time management" in services.timing_feedback(4, 90, 120)["feedback"][0], "answer within the limit is praised")
check(
    services.timing_feedback("x", "y", None) is None and services.timing_feedback(float("nan"), 1, 1) is None, "bad timing values ignored"
)
uid = db.create_user("pathuser", "x" * 20, "")["id"]
check(services.get_preferences(uid) == {"feedback_detail": "detailed", "pace": "standard", "pressure_seconds": 120}, "default preferences")
check(
    services.save_preferences(uid, "concise", "fast", 90) is None
    and services.get_preferences(uid) == {"feedback_detail": "concise", "pace": "fast", "pressure_seconds": 90},
    "preferences are saved per user",
)
check(
    services.save_preferences(uid, "huge", "fast", 90)
    and services.save_preferences(uid, "concise", "warp", 90)
    and services.save_preferences(uid, "concise", "fast", 5),
    "invalid preferences are refused",
)
check(services.get_preferences(uid)["pace"] == "fast", "a refused save changes nothing")

# ------------------------------------------------------------ learning path (database)
check(services.learning_path_for_user(uid)["has_data"] is False, "no sessions -> friendly message")
for texts in (["I do not know"] * 3, [x["model_answer"] for x in pool[:3]], [x["model_answer"] for x in pool[3:6]]):
    services.evaluate_submission(uid, "Python Developer", [{"id": pool[i]["id"], "answer": t} for i, t in enumerate(texts)])
lp = services.learning_path_for_user(uid)
check(lp["has_data"] and lp["sessions"] == 3 and lp["trend"] == "improving" and lp["next_steps"], "learning path sees the improvement")
check(
    set(lp["habits"]) == {"filler_per_100_words", "avg_response_delay_s", "avg_star_parts", "voice_tone"},
    "learning path tracks habits over time",
)
check(
    lp["weakest_dimension"] in ("Relevance", "Keyword Coverage", "Confidence", "Clarity")
    and lp["recommended_difficulty"] in ("easy", "medium", "hard"),
    "learning path names the weakest area and a difficulty",
)

# ------------------------------------------------------------ API
from fastapi.testclient import TestClient
from api.main import app

with TestClient(app) as client:
    client.post("/api/auth/register", json={"username": "paperuser", "password": "Test@12345", "confirm": "Test@12345", "email": ""})
    h = {
        "Authorization": "Bearer "
        + client.post("/api/auth/login", json={"username": "paperuser", "password": "Test@12345"}).json()["token"]
    }
    ct = client.get("/api/company-types", headers=h).json()
    check(len(ct) == 9 and ct[0]["tips"] and "note" in ct[0], "GET /api/company-types")
    for cid in ("service", "tcs"):
        r = client.post("/api/interview/start", headers=h, json={"role": "ML Engineer", "num_questions": 3, "company_type": cid})
        check(r.status_code == 200 and len(r.json()["questions"]) == 3, "interview start with company " + cid)
    check(
        client.post("/api/interview/start", headers=h, json={"role": "ML Engineer", "company_type": "bank"}).status_code == 422,
        "unknown company refused",
    )
    check(client.get("/api/preferences", headers=h).json()["pace"] == "standard", "GET /api/preferences defaults")
    r = client.put("/api/preferences", headers=h, json={"feedback_detail": "concise", "pace": "gentle", "pressure_seconds": 60})
    check(r.status_code == 200 and r.json()["pace"] == "gentle", "PUT /api/preferences saves")
    check(
        client.put("/api/preferences", headers=h, json={"feedback_detail": "x", "pace": "gentle", "pressure_seconds": 60}).status_code
        == 422,
        "bad preference refused",
    )
    check(
        client.put("/api/preferences", headers=h, json={"feedback_detail": "concise", "pace": "gentle", "pressure_seconds": 5}).status_code
        == 422,
        "time limit out of range refused",
    )

    answers = []
    step = client.post("/api/adaptive/step", headers=h, json={"role": "Python Developer", "total": 3, "answers": []}).json()
    check(step["next_question"] and not step["finished"] and "reason" in step, "adaptive step 0 returns the first question")
    for _ in range(3):
        qq = services.find_question(step["next_question"]["id"])
        answers.append({"id": qq["id"], "answer": qq["model_answer"]})
        step = client.post("/api/adaptive/step", headers=h, json={"role": "Python Developer", "total": 3, "answers": answers}).json()
    check(
        step["finished"] and step["next_question"] is None and len(step["evaluations"]) == 3,
        "adaptive interview finishes and returns all evaluations",
    )
    check(step["theta"] > 0, "a strong candidate ends above average")
    check(
        client.post(
            "/api/adaptive/step", headers=h, json={"role": "Python Developer", "total": 3, "answers": [{"id": "nope", "answer": "x"}]}
        ).status_code
        == 400,
        "unknown question id -> 400",
    )
    check(
        client.post("/api/adaptive/step", headers=h, json={"role": "Nobody", "total": 3, "answers": []}).status_code == 404,
        "unknown role -> 404",
    )

    frames = [{"t": i * 5, "frontal": True, "cx": 0.5, "cy": 0.4, "size": 0.3, "smile": False} for i in range(12)]
    for a_ in answers:
        a_.update({"delay_s": 30, "time_s": 130, "limit_s": 120})
    r = client.post(
        "/api/interview/submit",
        headers=h,
        json={
            "role": "Python Developer",
            "answers": answers,
            "integrity": {"monitored": True, "frames_checked": 12, "duration_s": 60, "events": [], "frames": frames},
        },
    )
    out = r.json()
    check(
        r.status_code == 200
        and out["summary"]["body_language"]["available"]
        and out["summary"]["body_language"]["eye_contact_pct"] == 100.0,
        "submit with camera samples stores a body language report",
    )
    check(
        out["evaluations"][0]["timing"]["delay_s"] == 30 and any("seconds to start" in x for x in out["evaluations"][0]["feedback"]),
        "timing feedback stored with the answer",
    )
    pdf = client.get(f"/api/sessions/{out['session_id']}/report.pdf", headers=h)
    check(pdf.status_code == 200 and pdf.content[:4] == b"%PDF", "session PDF with body language renders")
    check(
        client.get("/api/learning-path", headers=h).json()["has_data"]
        and client.get("/api/dashboard", headers=h).json()["learning_path"]["has_data"],
        "learning path in its own endpoint and in the dashboard",
    )
    check(
        client.post(
            "/api/proctor/frame", headers=h, files={"file": ("f.jpg", cv2.imencode(".jpg", face)[1].tobytes(), "image/jpeg")}
        ).json()["metrics"]["frontal"]
        is True,
        "frame endpoint returns metrics",
    )

print(f"All {PASSED} paper-feature checks passed.")
