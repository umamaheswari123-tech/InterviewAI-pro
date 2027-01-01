"""Placement readiness score: one explainable 0-100 number built from what the learner has actually done.
Components that were never attempted are left out and the remaining weights are re-scaled, so a new
user is not punished for a part they have not tried yet (it is reported as 'not attempted')."""

from datetime import datetime, timedelta

from modules import db

WEIGHTS = {"Interview practice": 35, "Resume": 20, "Aptitude": 20, "Coding": 15, "Consistency": 10}


def compute(user_id, now=None):
    now = now or datetime.now()
    sessions = [s for s in db.get_sessions(user_id) if s["summary"].get("answered", 1) > 0]  # blank submits do not count
    apt_all = db.get_aptitude_results(user_id)
    apt = [a for a in apt_all if a.get("category") != "coding"][-5:]
    coding = [a for a in apt_all if a.get("category") == "coding"][-8:]
    analyses = db.list_resume_analyses(user_id)

    def interview_value():
        last = sessions[-5:]
        vals = [float(s["summary"].get("avg_overall_score", 0)) for s in last]
        return round(sum(vals) / len(vals), 1) if vals else None

    def pct(rows):
        rows = [r for r in rows if r.get("total")]
        return round(sum(100 * r["score"] / r["total"] for r in rows) / len(rows), 1) if rows else None

    recent = 0
    for s in sessions:
        try:
            if datetime.strptime(s["timestamp"][:16], "%Y-%m-%d %H:%M") >= now - timedelta(days=14):
                recent += 1
        except Exception:
            pass
    consistency = None if not (sessions or apt_all) else min(100.0, round(100 * recent / 4, 1))
    values = {
        "Interview practice": interview_value(),
        "Resume": (analyses[-1]["score"] if analyses else None),
        "Aptitude": pct(apt),
        "Coding": pct(coding),
        "Consistency": consistency,
    }
    tips = {
        "Interview practice": "Do a mock interview and read the model answers for your weakest questions.",
        "Resume": "Upload your resume in the Resume Analyzer and fix the top items.",
        "Aptitude": "Take an aptitude test; practise the section you score lowest in.",
        "Coding": "Solve a few problems in the Coding Round.",
        "Consistency": "Practise at least 4 times in two weeks.",
    }
    comps, used, total = [], 0.0, 0.0
    for name, w in WEIGHTS.items():
        v = values[name]
        comps.append({"name": name, "value": v, "weight": w, "tip": None if (v is not None and v >= 75) else tips[name]})
        if v is not None:
            used += w
            total += w * v
    score = round(total / used) if used else 0
    level = (
        ("Placement ready" if score >= 80 else "Almost there" if score >= 60 else "Building up" if score >= 40 else "Just starting")
        if used
        else "Not started"
    )
    actions = [c["tip"] for c in sorted(comps, key=lambda c: (c["value"] is not None, c["value"] or 0)) if c["tip"]][:3]
    return {
        "score": score,
        "level": level,
        "components": comps,
        "next_actions": actions,
        "coverage": round(100 * used / sum(WEIGHTS.values())),
    }
