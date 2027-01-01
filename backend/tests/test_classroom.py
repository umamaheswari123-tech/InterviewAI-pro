"""Classes, assignments and human review of the scorer."""

from test_phase1 import c_factory, ok, register, done

from api.classroom import spearman

with c_factory() as c:
    teacher, t = register(c, "teacher")
    second, t2 = register(c, "teacher2")
    stu, s = register(c, "learner")
    from modules import db

    db.set_user_role(t["id"], "faculty")
    db.set_user_role(t2["id"], "faculty")

    ok(c.post("/api/classes", json={"name": "CSE A"}, headers=stu).status_code == 403, "students cannot create")
    code = c.post("/api/classes", json={"name": "CSE A"}, headers=teacher).json()["code"]
    ok(c.post("/api/classes/join", json={"code": code.lower()}, headers=stu).status_code == 200, "join")
    ok(c.post("/api/classes/join", json={"code": code}, headers=stu).status_code == 200, "join twice is harmless")
    cid = c.get("/api/classes", headers=teacher).json()["owned"][0]["id"]
    ok(c.get(f"/api/classes/{cid}/progress", headers=second).status_code == 404, "other faculty cannot see")
    task = {"title": "Week 1", "role": "Python Developer", "due": "2099-01-01"}
    ok(c.post(f"/api/classes/{cid}/assignments", json=task, headers=teacher).status_code == 200, "assign")

    def interview():
        qs = c.post("/api/interview/start", json={"role": "Python Developer", "num_questions": 2}, headers=stu).json()["questions"]
        answers = [{"id": q["id"], "answer": "Python is a language I used in my project."} for q in qs]
        ok(c.post("/api/interview/submit", json={"role": "Python Developer", "answers": answers}, headers=stu).status_code == 200, "submit")

    interview()
    ok(c.get("/api/review/next", headers=teacher).json()["item"] is None, "no consent, nothing to review")
    ok(c.get(f"/api/classes/{cid}/progress", headers=teacher).json()["students"][0]["scores"][0] is not None, "score shown")
    c.put("/api/review/consent", json={"allow": True}, headers=stu)
    interview()
    item = c.get("/api/review/next", headers=teacher).json()["item"]
    ok("learner" not in str(item), "no name in review item")
    rating = {"session_id": item["session_id"], "idx": item["idx"], "score": 3}
    ok(c.post("/api/review/rate", json=rating, headers=stu).status_code == 403, "students cannot rate")
    ok(c.post("/api/review/rate", json=rating, headers=teacher).status_code == 200, "rate")
    ok(c.post("/api/review/rate", json=rating, headers=teacher).status_code == 409, "no double rating")
    ok(c.post("/api/review/rate", json=rating, headers=second).status_code == 200, "second rater")
    report = c.get("/api/review/report", headers=teacher).json()
    ok(report["rated_by_two"] == 1 and report["scorer_vs_humans"] is None, "no figure from too little data")
    ok(spearman([1, 2, 3], [10, 20, 30]) == 1 and spearman([1, 2, 3], [3, 2, 1]) == -1 and spearman([1, 1], [1, 2]) is None, "correlation")
    prop = {
        "role": "Python Developer",
        "type": "technical",
        "difficulty": "easy",
        "question": "What is a set?",
        "model_answer": "An unordered collection of unique items.",
        "keywords": "unique",
    }
    ok(c.post("/api/faculty/questions", json=prop, headers=stu).status_code == 403, "students cannot propose")
    ok(c.post("/api/faculty/questions", json=prop, headers=teacher).status_code == 200, "faculty proposes")
    ok(db.list_questions()[-1]["active"] == 0, "waits for approval")
    qid = c.post("/api/interview/start", json={"role": "Python Developer", "num_questions": 1}, headers=stu).json()["questions"][0]["id"]
    f = c.post("/api/voice/follow-up", json={"id": qid, "answer": "no idea"}, headers=stu)
    ok(f.status_code == 200 and "question" in f.json(), "follow-up")
    ok(c.post("/api/voice/follow-up", json={"id": "nope", "answer": "x"}, headers=stu).status_code == 404, "unknown question")
    c.put("/api/review/consent", json={"allow": False}, headers=stu)
    ok("answer_text" not in str(db.get_sessions(s["id"])), "withdrawing removes stored answers")
    c.delete("/api/me/history", headers=stu)
    ok(
        c.get("/api/review/report", headers=teacher).json()["rated_by_two"] == 0
        and not db.engine.connect().execute(db.ratings.select()).all(),
        "ratings removed",
    )
    ok(c.delete(f"/api/classes/{cid}", headers=teacher).status_code == 200, "delete class")
    ok(c.delete("/api/me", headers=stu).status_code == 200, "delete account")

done("classroom")
