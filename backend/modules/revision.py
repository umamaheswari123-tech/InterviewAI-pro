"""Spaced revision of weak answers (a simplified SM-2 schedule).

A question scored below WEAK_BELOW enters the queue and comes back after 1 day. Each good review
(75+) pushes the next review further away (1, 3, then interval x ease days); four good reviews in a
row graduate the question out of the queue. A bad review resets it to 1 day."""
from datetime import datetime, timedelta

from modules import db

FMT = "%Y-%m-%d %H:%M"
WEAK_BELOW = 60
GOOD_FROM = 75
GRADUATE_AFTER = 4


def _now():
    return datetime.now()


def review(user_id, question_id, role, score, now=None):
    """Apply one result. Returns {'status': 'queued'|'scheduled'|'mastered'|'ignored', 'next_in_days': int}."""
    now = now or _now()
    item = db.revision_get(user_id, question_id)
    score = float(score)
    if item is None:
        if score >= WEAK_BELOW:
            return {"status": "ignored", "next_in_days": 0}
        db.revision_save(user_id, question_id, role, (now + timedelta(days=1)).strftime(FMT), 1, 2.5, 0, score)
        return {"status": "queued", "next_in_days": 1}
    interval, ease, reps = item["interval_days"], item["ease"], item["reps"]
    if score >= GOOD_FROM:
        reps += 1
        if reps >= GRADUATE_AFTER:
            db.revision_delete(user_id, question_id)
            return {"status": "mastered", "next_in_days": 0}
        interval = 1 if reps == 1 else 3 if reps == 2 else max(4, round(interval * ease))
        ease = min(3.0, ease + 0.1)
    elif score >= WEAK_BELOW:
        interval = max(1, interval)
    else:
        reps, interval, ease = 0, 1, max(1.3, ease - 0.2)
    db.revision_save(user_id, question_id, role or item["role"], (now + timedelta(days=interval)).strftime(FMT),
                     interval, ease, reps, score)
    return {"status": "scheduled", "next_in_days": interval}


def enqueue(user_id, questions, evaluations):
    """Called after every interview: weak answers join the queue, answers already in it are re-scheduled."""
    for q, ev in zip(questions, evaluations):
        try:
            review(user_id, q["id"], q.get("role", ""), ev.get("overall_score", 0))
        except Exception:                       # revision must never break an interview submit
            pass


def due(user_id, limit=10, now=None):
    now = now or _now()
    return db.revision_due(user_id, now.strftime(FMT), limit)


def counts(user_id, now=None):
    now = now or _now()
    return db.revision_counts(user_id, now.strftime(FMT))
