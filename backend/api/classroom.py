"""Classes with assignments, and human review of the answer scorer."""
import json
import secrets
from datetime import date

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError

from modules import db

MIN_RATED = 30     # below this many rated answers, no agreement figure is shown


class ClassIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class JoinIn(BaseModel):
    code: str = Field(min_length=4, max_length=12)


class AssignmentIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    role: str = Field(min_length=2, max_length=80)
    due: date


class ConsentIn(BaseModel):
    allow: bool


class RatingIn(BaseModel):
    session_id: int = Field(ge=1, le=2**31 - 1)
    idx: int = Field(ge=0, le=100)
    score: int = Field(ge=1, le=5)


def _rows(query):
    with db.engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(query)]


def _write(query):
    with db.engine.begin() as conn:
        return conn.execute(query)


def _owned(class_id, user):
    found = _rows(select(db.classes).where(db.classes.c.id == class_id))
    if not found or (user["role"] != "admin" and found[0]["owner_id"] != user["id"]):
        raise HTTPException(404, "Class not found.")
    return found[0]


def _ranks(values):
    order = sorted(values)
    return [order.index(v) + (order.count(v) + 1) / 2 for v in values]


def spearman(a, b):
    """Rank correlation from -1 to 1, or None when it cannot be computed."""
    if len(a) < 2:
        return None
    x, y = _ranks(a), _ranks(b)
    mx, my = sum(x) / len(x), sum(y) / len(y)
    top = sum((i - mx) * (j - my) for i, j in zip(x, y))
    bottom = (sum((i - mx) ** 2 for i in x) * sum((j - my) ** 2 for j in y)) ** 0.5
    return round(top / bottom, 2) if bottom else None


def _reviewable():
    """Every typed answer from users who currently allow review."""
    s = db.sessions.c
    query = select(s.id, s.user_id, s.evaluations_json).where(
        s.user_id.in_(select(db.consents.c.user_id))).order_by(s.id.desc()).limit(500)
    for row in _rows(query):
        for idx, ev in enumerate(json.loads(row["evaluations_json"])):
            if ev.get("answer_text", "").strip():
                yield row["id"], row["user_id"], idx, ev


def register(app, current_user, faculty_user):

    @app.get("/api/review/consent")
    def get_consent(user=Depends(current_user)):
        return {"allow": db.has_consent(user["id"])}

    @app.put("/api/review/consent")
    def set_consent(body: ConsentIn, user=Depends(current_user)):
        _write(delete(db.consents).where(db.consents.c.user_id == user["id"]))
        if body.allow:
            _write(insert(db.consents).values(user_id=user["id"]))
        else:
            db.forget_answer_texts(user["id"])
        return {"allow": body.allow}

    @app.get("/api/review/next")
    def review_next(user=Depends(faculty_user)):
        counts, mine = {}, set()
        for r in _rows(select(db.ratings)):
            key = (r["session_id"], r["idx"])
            counts[key] = counts.get(key, 0) + 1
            if r["rater_id"] == user["id"]:
                mine.add(key)
        open_items = [(counts.get((s, i), 0) != 1, s, i, ev) for s, owner, i, ev in _reviewable()
                      if owner != user["id"] and (s, i) not in mine and counts.get((s, i), 0) < 2]
        if not open_items:
            return {"item": None}
        _, sid, idx, ev = min(open_items, key=lambda t: t[0])   # finish half-rated answers first
        return {"item": {"session_id": sid, "idx": idx, "question": ev["question"], "answer": ev["answer_text"]}}

    @app.post("/api/review/rate")
    def review_rate(body: RatingIn, user=Depends(faculty_user)):
        if not any((s, i) == (body.session_id, body.idx) and owner != user["id"] for s, owner, i, _ in _reviewable()):
            raise HTTPException(404, "Answer not available for review.")
        try:
            _write(insert(db.ratings).values(rater_id=user["id"], **body.model_dump()))
        except IntegrityError:
            raise HTTPException(409, "You already rated this answer.")
        return {"ok": True}

    @app.get("/api/review/report")
    def review_report(user=Depends(faculty_user)):
        scores = {}
        for r in _rows(select(db.ratings).order_by(db.ratings.c.id)):
            scores.setdefault((r["session_id"], r["idx"]), []).append(r["score"])
        pairs = [(scores[(s, i)], ev["overall_score"]) for s, _, i, ev in _reviewable()
                 if len(scores.get((s, i), [])) >= 2]
        enough = len(pairs) >= MIN_RATED
        return {"rated_by_two": len(pairs), "needed": MIN_RATED,
                "raters_agreement": spearman([p[0][0] for p in pairs], [p[0][1] for p in pairs]) if enough else None,
                "scorer_vs_humans": spearman([sum(p[0][:2]) / 2 for p in pairs], [p[1] for p in pairs]) if enough else None}

    @app.post("/api/classes")
    def create_class(body: ClassIn, user=Depends(faculty_user)):
        total = _rows(select(func.count().label("n")).select_from(db.classes).where(db.classes.c.owner_id == user["id"]))
        if total[0]["n"] >= 50:
            raise HTTPException(400, "Class limit reached.")
        code = secrets.token_hex(4).upper()
        _write(insert(db.classes).values(name=body.name.strip(), code=code, owner_id=user["id"]))
        db.add_audit(user["username"], "class.create", body.name)
        return {"code": code}

    @app.post("/api/classes/join")
    def join_class(body: JoinIn, user=Depends(current_user)):
        found = _rows(select(db.classes).where(db.classes.c.code == body.code.strip().upper()))
        if not found:
            raise HTTPException(404, "No class with that code.")
        try:
            _write(insert(db.class_members).values(class_id=found[0]["id"], user_id=user["id"]))
        except IntegrityError:
            pass                                    # already a member
        return {"name": found[0]["name"]}

    @app.get("/api/classes")
    def list_classes(user=Depends(current_user)):
        c, m, a = db.classes.c, db.class_members.c, db.assignments.c
        owned = _rows(select(db.classes).where(c.owner_id == user["id"]).order_by(c.id))
        joined = _rows(select(db.classes).where(c.id.in_(select(m.class_id).where(m.user_id == user["id"]))))
        done = db.get_sessions(user["id"]) if joined else []
        for k in joined:
            k.pop("code"), k.pop("owner_id")
            k["assignments"] = _rows(select(db.assignments).where(a.class_id == k["id"]).order_by(a.due))
            for t in k["assignments"]:
                t["best"] = _best(done, t)
        return {"owned": owned, "joined": joined}

    @app.delete("/api/classes/{class_id}")
    def delete_class(class_id: int, user=Depends(faculty_user)):
        found = _owned(class_id, user)
        for t in (db.class_members, db.assignments):
            _write(delete(t).where(t.c.class_id == class_id))
        _write(delete(db.classes).where(db.classes.c.id == class_id))
        db.add_audit(user["username"], "class.delete", found["name"])
        return {"ok": True}

    @app.post("/api/classes/{class_id}/assignments")
    def add_assignment(class_id: int, body: AssignmentIn, user=Depends(faculty_user)):
        _owned(class_id, user)
        _write(insert(db.assignments).values(class_id=class_id, title=body.title.strip(), role=body.role,
                                             created=db._now(), due=body.due.isoformat()))
        return {"ok": True}

    @app.get("/api/classes/{class_id}/progress")
    def progress(class_id: int, user=Depends(faculty_user)):
        _owned(class_id, user)
        a, m, u = db.assignments.c, db.class_members.c, db.users.c
        tasks = _rows(select(db.assignments).where(a.class_id == class_id).order_by(a.due))
        students = _rows(select(u.id, u.username).where(
            u.id.in_(select(m.user_id).where(m.class_id == class_id))).order_by(u.username))
        for s in students:
            done = db.get_sessions(s["id"])
            s["scores"] = [_best(done, t) for t in tasks]
        return {"assignments": tasks, "students": students}


def _best(done, task):
    """Best score for the task's role between the day it was set and its due date, or None."""
    scores = [s["summary"].get("avg_overall_score", 0) for s in done
              if s["role"] == task["role"] and s["timestamp"] >= task["created"] and s["timestamp"][:10] <= task["due"]]
    return max(scores) if scores else None
