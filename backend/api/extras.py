"""Additional endpoints: account recovery, resume history and report, readiness, spaced revision,
placement simulation, admin import/analytics/password reset and the optional AI coach.
Registered from api/main.py with register(app, current_user, admin_user)."""

import secrets
import string
from typing import Optional

from fastapi import Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from modules import ai_coach, auth, db, pdf_report, readiness, revision, services
from modules.interview_engine import evaluate_answer


class ResetIn(BaseModel):
    username: str = Field(max_length=40)
    recovery_code: str = Field(max_length=40)
    new_password: str = Field(max_length=128)


class CodeIn(BaseModel):
    password: str = Field(max_length=128)


class RevisionAnswerIn(BaseModel):
    id: str = Field(max_length=40)
    answer: str = Field("", max_length=6000)


class SimulationIn(BaseModel):
    aptitude_pct: Optional[float] = Field(None, ge=0, le=100)
    technical_score: Optional[float] = Field(None, ge=0, le=100)
    hr_score: Optional[float] = Field(None, ge=0, le=100)


class CoachIn(BaseModel):
    kind: str = Field("answer", pattern="^(answer|bullets)$")
    question: str = Field("", max_length=600)
    answer: str = Field("", max_length=3000)
    role: str = Field("", max_length=80)
    bullets: list = Field(default_factory=list, max_length=6)


def _temp_password():
    alphabet = string.ascii_letters + string.digits
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(10))
        if any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def register(app, current_user, admin_user, faculty_user):
    # ------------------------------------------------------------ account recovery
    @app.post("/api/auth/reset")
    def reset_password(body: ResetIn):
        code, err = auth.reset_password_with_code(body.username, body.recovery_code, body.new_password)
        if err:
            raise HTTPException(429 if "Too many" in err else 400, err)
        return {"ok": True, "recovery_code": code}

    @app.post("/api/me/recovery-code")
    def new_recovery_code(body: CodeIn, user=Depends(current_user)):
        row = db.get_user(user["username"])
        if not row or not auth.verify_password(body.password, row["password_hash"]):
            raise HTTPException(400, "Password is incorrect.")
        return {"recovery_code": auth.issue_recovery_code(row["id"])}

    @app.put("/api/admin/users/{user_id}/password")
    def admin_reset_password(user_id: int, user=Depends(admin_user)):
        target = next((u for u in db.list_users() if u["id"] == user_id), None)
        if not target:
            raise HTTPException(404, "User not found.")
        pw = _temp_password()
        db.set_password_hash(user_id, auth.hash_password(pw))
        db.add_audit(user["username"], "user.password_reset", target["username"])
        return {"username": target["username"], "temporary_password": pw}

    # ------------------------------------------------------------ resume history
    @app.get("/api/resume/history")
    def resume_history(user=Depends(current_user)):
        return db.list_resume_analyses(user["id"])

    @app.get("/api/resume/history/{analysis_id}")
    def resume_history_item(analysis_id: int, user=Depends(current_user)):
        item = db.get_resume_analysis(user["id"], analysis_id)
        if not item:
            raise HTTPException(404, "Analysis not found.")
        return item

    @app.get("/api/resume/history/{analysis_id}/report.pdf")
    def resume_report(analysis_id: int, user=Depends(current_user)):
        item = db.get_resume_analysis(user["id"], analysis_id)
        if not item:
            raise HTTPException(404, "Analysis not found.")
        pdf = pdf_report.generate_resume_pdf(item["analysis"], item["filename"])
        return Response(
            pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="resume_report_{analysis_id}.pdf"'}
        )

    # ------------------------------------------------------------ readiness + simulation
    @app.get("/api/readiness")
    def get_readiness(user=Depends(current_user)):
        return readiness.compute(user["id"])

    @app.post("/api/simulation/save")
    def simulation_save(body: SimulationIn, user=Depends(current_user)):
        parts = {"Aptitude": body.aptitude_pct, "Technical interview": body.technical_score, "HR interview": body.hr_score}
        weights = {"Aptitude": 25, "Technical interview": 45, "HR interview": 30}
        done = {k: v for k, v in parts.items() if v is not None}
        if not done:
            raise HTTPException(400, "Complete at least one round.")
        total = sum(weights[k] for k in done)
        score = round(sum(weights[k] * v for k, v in done.items()) / total)
        result = {
            "score": score,
            "rounds": [{"name": k, "value": round(v, 1), "weight": weights[k]} for k, v in done.items()],
            "skipped": [k for k, v in parts.items() if v is None],
        }
        db.save_simulation(user["id"], result)
        return {**result, "readiness": readiness.compute(user["id"])}

    @app.get("/api/simulation/history")
    def simulation_history(user=Depends(current_user)):
        return db.list_simulations(user["id"])

    # ------------------------------------------------------------ spaced revision
    @app.get("/api/revision")
    def revision_queue(user=Depends(current_user)):
        items = []
        for it in revision.due(user["id"]):
            q = services.find_question(it["question_id"])
            if q:
                items.append({**services.public_question(q), "last_score": it["last_score"], "reps": it["reps"]})
            else:  # question was removed by an admin
                db.revision_delete(user["id"], it["question_id"])
        return {"counts": revision.counts(user["id"]), "items": items}

    @app.post("/api/revision/answer")
    def revision_answer(body: RevisionAnswerIn, user=Depends(current_user)):
        q = services.find_question(body.id)
        if q is None:
            raise HTTPException(404, "Question not found.")
        ev = evaluate_answer(q, body.answer)
        out = revision.review(user["id"], q["id"], q.get("role", ""), ev["overall_score"])
        return {"evaluation": ev, "model_answer": q["model_answer"], "revision": out}

    # ------------------------------------------------------------ admin: import + analytics
    @app.post("/api/admin/questions/import")
    async def admin_import(file: UploadFile = File(...), user=Depends(admin_user)):
        data = await file.read()
        if len(data) > 1024 * 1024:
            raise HTTPException(413, "CSV too large (max 1 MB).")
        try:
            result = services.import_questions_csv(data.decode("utf-8", errors="replace"), user["id"])
            db.add_audit(user["username"], "question.import", f"{result['added']} added")
            return result
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/admin/analytics")
    def admin_analytics(user=Depends(admin_user)):
        return db.role_analytics()

    # ------------------------------------------------------------ faculty batch view (scores only, never answers or resume text)
    def _batch_rows():
        from datetime import datetime, timedelta

        now = datetime.now()
        rows = []
        for u in db.list_users():
            if u["role"] != "user":
                continue
            sess = [s for s in db.get_sessions(u["id"]) if s["summary"].get("answered", 1) > 0]
            apt = db.get_aptitude_results(u["id"])
            res = db.list_resume_analyses(u["id"])
            stamps = [x["timestamp"] for x in sess + apt + res if x.get("timestamp")]
            last = max(stamps) if stamps else None
            try:
                inactive = (not last) or datetime.strptime(last[:16], "%Y-%m-%d %H:%M") < now - timedelta(days=14)
            except ValueError:
                inactive = False
            rd = readiness.compute(u["id"], now)
            rows.append(
                {
                    "username": u["username"],
                    "interviews": len(sess),
                    "avg_interview": round(sum(s["summary"].get("avg_overall_score", 0) for s in sess[-5:]) / len(sess[-5:]), 1)
                    if sess
                    else None,
                    "aptitude_tests": len(apt),
                    "resume_score": res[-1]["score"] if res else None,
                    "readiness": rd["score"] if rd["coverage"] else None,
                    "level": rd["level"],
                    "last_active": last,
                    "inactive": inactive,
                }
            )
        return rows

    @app.get("/api/faculty/batch")
    def faculty_batch(user=Depends(faculty_user)):
        rows = _batch_rows()
        scored = [r["readiness"] for r in rows if r["readiness"] is not None]
        buckets = {"0-39": 0, "40-59": 0, "60-79": 0, "80-100": 0}
        for v in scored:
            buckets["0-39" if v < 40 else "40-59" if v < 60 else "60-79" if v < 80 else "80-100"] += 1
        return {
            "students": rows,
            "summary": {
                "total": len(rows),
                "inactive": sum(1 for r in rows if r["inactive"]),
                "avg_readiness": round(sum(scored) / len(scored), 1) if scored else None,
                "distribution": buckets,
                "needs_attention": [r["username"] for r in rows if r["inactive"] or (r["readiness"] is not None and r["readiness"] < 40)][
                    :20
                ],
            },
        }

    @app.get("/api/faculty/batch.csv")
    def faculty_batch_csv(user=Depends(faculty_user)):
        import csv
        import io

        buf = io.StringIO()
        cols = [
            "username",
            "interviews",
            "avg_interview",
            "aptitude_tests",
            "resume_score",
            "readiness",
            "level",
            "last_active",
            "inactive",
        ]
        w = csv.DictWriter(buf, fieldnames=cols)
        w.writeheader()
        for r in _batch_rows():
            w.writerow({c: ("" if r[c] is None else r[c]) for c in cols})
        return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="batch_progress.csv"'})

    # ------------------------------------------------------------ optional AI coach
    @app.get("/api/ai/status")
    def ai_status(user=Depends(current_user)):
        return {"enabled": ai_coach.available()}

    @app.post("/api/ai/coach")
    def ai_coach_run(body: CoachIn, user=Depends(current_user)):
        if not ai_coach.available():
            raise HTTPException(503, "The AI coach is not configured on this server.")
        try:
            if body.kind == "bullets":
                return {"text": ai_coach.improve_bullets([str(b) for b in body.bullets])}
            if len(body.answer.strip()) < 10:
                raise HTTPException(400, "Write your answer first.")
            return {"text": ai_coach.improve_answer(body.question, body.answer, body.role)}
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(502, "The AI service did not answer. Try again later.")
