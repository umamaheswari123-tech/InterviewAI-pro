"""
InterviewAI Pro - REST API (FastAPI)

Serves the React web app in frontend/web/dist (if built) and a JSON API under /api/*.
Run (from the project folder):   uvicorn api.main:app --app-dir backend --port 8000        then open http://localhost:8000
Docs:  http://localhost:8000/docs   (interactive API documentation)

Authentication: JWT bearer tokens (HS256, 12 h). Secret: JWT_SECRET env var, or an auto-generated
secret stored in data/.jwt_secret. Everything else (database, scoring, coding sandbox) is shared
with the Streamlit app through modules/services.py.
"""

import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import jwt
import logging

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from modules import aptitude, auth, coding, db, pdf_report, proctor, ratelimit, services, speech_analysis, voice_input

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(os.path.dirname(ROOT), "frontend", "web", "dist")
SECRET_FILE = os.path.join(ROOT, "data", ".jwt_secret")
TOKEN_HOURS = 12
MAX_UPLOAD = 6 * 1024 * 1024
log = logging.getLogger("interviewai.api")


def _jwt_secret():
    env = os.environ.get("JWT_SECRET", "").strip()
    if env:
        return env
    try:
        if os.path.exists(SECRET_FILE):
            return open(SECRET_FILE, encoding="utf-8").read().strip()
        os.makedirs(os.path.dirname(SECRET_FILE), exist_ok=True)
        value = secrets.token_hex(32)
        with open(SECRET_FILE, "w", encoding="utf-8") as f:
            f.write(value)
        return value
    except OSError:
        return secrets.token_hex(32)   # read-only filesystem: per-process secret


JWT_SECRET = _jwt_secret()


def _setup_logging():
    """Errors and warnings go to the console and to data/app.log (rotating, 1 MB x 3)."""
    from logging.handlers import RotatingFileHandler
    root = logging.getLogger("interviewai")
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(sh)
    try:
        fh = RotatingFileHandler(os.path.join(ROOT, "data", "app.log"), maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        pass


@asynccontextmanager
async def lifespan(_app):
    _setup_logging()
    db.init_db()
    if os.environ.get("RENDER") and db.engine.dialect.name == "sqlite":
        log.warning("Running on Render with SQLite: the free disk is wiped on every deploy. Set DATABASE_URL to PostgreSQL.")
    yield


app = FastAPI(title="InterviewAI Pro API", version="5.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Slow down password guessing and abuse (per client address, in memory). RATE_LIMIT=off disables it."""
    if ratelimit.enabled():
        bucket = ratelimit.bucket_for(request.url.path, request.method)
        if bucket:
            client = ratelimit.client_address(request.headers, request.client.host if request.client else "")
            if not ratelimit.LIMITERS[bucket].allow(f"{client}:{bucket}"):
                return JSONResponse({"detail": "Too many requests. Please wait a minute and try again."}, status_code=429,
                                    headers={"Retry-After": "60"})
    return await call_next(request)


# The Python worker may load Pyodide from jsDelivr and nothing else (student code cannot call this API).
_WORKER_CSP = ("default-src 'none'; script-src 'self' https://cdn.jsdelivr.net 'wasm-unsafe-eval' 'unsafe-eval'; "
               "connect-src https://cdn.jsdelivr.net")
_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "media-src 'self' blob:; connect-src 'self'; font-src 'self' data:; object-src 'none'; base-uri 'self'; "
        "frame-ancestors 'none'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi")):          # the API docs page loads a CDN script
        resp.headers.setdefault("Content-Security-Policy", _WORKER_CSP if request.url.path == "/py-worker.js" else _CSP)
    if request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https":
        resp.headers.setdefault("Strict-Transport-Security", "max-age=15552000")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    """Never show a stack trace to the user; log it with a reference they can quote."""
    ref = secrets.token_hex(4)
    log.exception("Unhandled error ref=%s %s %s", ref, request.method, request.url.path)
    return JSONResponse({"detail": f"Something went wrong on the server (reference {ref})."}, status_code=500)


# ------------------------------------------------------------------ auth helpers
def make_token(user):
    exp = datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)
    row = db.get_user(user["username"]) or {}
    return jwt.encode({"sub": user["username"], "exp": exp, "tv": int(row.get("token_version") or 0)}, JWT_SECRET, algorithm="HS256")


from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
_bearer = HTTPBearer(auto_error=False)


def current_user(cred: Optional[HTTPAuthorizationCredentials] = Depends(_bearer)):
    if cred is None:
        raise HTTPException(401, "Not authenticated.")
    try:
        payload = jwt.decode(cred.credentials, JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Session expired. Please log in again.")
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid token.")
    row = db.get_user(payload.get("sub", ""))
    if not row:
        raise HTTPException(401, "Account no longer exists.")
    if int(payload.get("tv", 0)) != int(row.get("token_version") or 0):
        raise HTTPException(401, "Your password was changed. Please log in again.")
    return {"id": row["id"], "username": row["username"], "email": row["email"], "role": row["role"]}


def admin_user(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user


def faculty_user(user=Depends(current_user)):
    if user["role"] not in ("admin", "faculty"):
        raise HTTPException(403, "Faculty or administrator access required.")
    return user


from api import bodylimit, classroom, email_reset, extras, tools3  # noqa: E402  (needs current_user / admin_user from above)
extras.register(app, current_user, admin_user, faculty_user)
classroom.register(app, current_user, faculty_user)
tools3.register(app, current_user, faculty_user)
email_reset.register(app)
app.add_middleware(bodylimit.BodyLimit)


async def read_upload(file: UploadFile):
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File too large (max 6 MB).")
    if not data:
        raise HTTPException(400, "Empty file.")
    return data


# ------------------------------------------------------------------ schemas
class RegisterIn(BaseModel):
    username: str
    password: str
    confirm: str
    email: str = ""


class LoginIn(BaseModel):
    username: str
    password: str


class PasswordIn(BaseModel):
    old_password: str
    new_password: str


class InterviewStartIn(BaseModel):
    role: str = Field(max_length=80)
    category: str = Field("all", max_length=20)
    difficulty: str = "all"
    num_questions: int = Field(3, ge=1, le=10)
    use_resume: bool = False
    matched_skills: List[str] = Field(default_factory=list, max_length=200)
    missing_skills: List[str] = Field(default_factory=list, max_length=200)
    level: str = Field("", pattern="^(fresher|experienced)?$")
    company_type: str = Field("", pattern="^(service|product|startup|data_ai|tcs|infosys|wipro|cognizant|accenture)?$")


class SpeechIn(BaseModel):
    duration_s: float
    speaking_s: float
    pause_ratio: float
    pause_count: int
    long_pause_count: int
    longest_pause_s: float
    mean_volume_db: float
    volume_variation_db: float
    silent: bool = False
    pitch_mean_hz: Optional[float] = None
    pitch_variation_st: Optional[float] = None
    tone_label: str = Field("not measured", max_length=20)


class AnswerIn(BaseModel):
    id: str
    answer: str = Field("", max_length=20000)
    delay_s: Optional[float] = Field(None, ge=0, le=3600)     # seconds before the candidate started answering
    time_s: Optional[float] = Field(None, ge=0, le=7200)      # seconds spent on the question
    limit_s: Optional[float] = Field(None, ge=0, le=3600)     # time limit in pressure mode
    speech: Optional[SpeechIn] = None


class IntegrityEventIn(BaseModel):
    type: str
    t: float = 0


class FrameSampleIn(BaseModel):
    t: float = 0
    frontal: Optional[bool] = None
    cx: Optional[float] = Field(None, ge=0, le=1.5)
    cy: Optional[float] = Field(None, ge=0, le=1.5)
    size: Optional[float] = Field(None, ge=0, le=1.5)
    smile: bool = False


class IntegrityIn(BaseModel):
    monitored: bool = True
    frames_checked: int = Field(0, ge=0, le=100000)
    duration_s: float = Field(0, ge=0)
    events: List[IntegrityEventIn] = Field(default_factory=list, max_length=600)
    frames: List[FrameSampleIn] = Field(default_factory=list, max_length=400)


class InterviewSubmitIn(BaseModel):
    role: str = Field(max_length=80)
    answers: List[AnswerIn] = Field(max_length=50)
    missing_skills: List[str] = Field(default_factory=list, max_length=200)
    integrity: Optional[IntegrityIn] = None


class AdaptiveStepIn(BaseModel):
    role: str = Field(max_length=80)
    total: int = Field(5, ge=2, le=10)
    answers: List[AnswerIn] = Field(default_factory=list, max_length=10)
    level: str = Field("", pattern="^(fresher|experienced)?$")
    company_type: str = Field("", pattern="^(service|product|startup|data_ai|tcs|infosys|wipro|cognizant|accenture)?$")
    matched_skills: List[str] = Field(default_factory=list, max_length=200)
    missing_skills: List[str] = Field(default_factory=list, max_length=200)


class PreferencesIn(BaseModel):
    feedback_detail: str = Field("detailed", pattern="^(concise|detailed)$")
    pace: str = Field("standard", pattern="^(gentle|standard|fast)$")
    pressure_seconds: int = Field(120, ge=30, le=600)


class AptitudeSubmitIn(BaseModel):
    category: str = Field("all", max_length=40)
    answers: Dict[str, Optional[int]] = Field(max_length=200)


class CodeSubmitIn(BaseModel):
    problem_id: str
    code: str
    save: bool = False


class CodeResultIn(BaseModel):
    problem_id: str = Field(max_length=20)
    passed: int = Field(ge=0, le=100)


class QuestionIn(BaseModel):
    role: str = Field(min_length=2, max_length=80)
    type: str = Field(pattern="^(technical|behavioral)$")
    difficulty: str = Field("medium", pattern="^(easy|medium|hard)$")
    question: str = Field(min_length=5, max_length=2000)
    model_answer: str = Field(min_length=5, max_length=6000)
    keywords: List[str] = Field(max_length=40)


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    jd_text: str = Field(max_length=20000)


class RoleIn(BaseModel):
    role: str = Field(pattern="^(user|admin|faculty)$")


# ------------------------------------------------------------------ auth
@app.post("/api/auth/register")
def register(body: RegisterIn):
    if auth.email_required() and not body.email.strip():
        raise HTTPException(400, "Email is required.")
    user, err = auth.register(body.username, body.password, body.confirm, body.email)
    if err:
        raise HTTPException(400, err)
    code = user.pop("recovery_code", None)
    return {"token": make_token(user), "user": user, "recovery_code": code}


@app.post("/api/auth/login")
def login(body: LoginIn):
    if ratelimit.enabled() and not ratelimit.LIMITERS["user"].allow("login:" + body.username.strip().lower()):
        raise HTTPException(429, "Too many login attempts for this account. Please wait a minute.")
    user, err = auth.login_with_status(body.username, body.password)
    if err:
        raise HTTPException(429 if "Too many" in err else 401, err)
    return {"token": make_token(user), "user": user}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


class EmailIn(BaseModel):
    password: str = Field(max_length=128)
    email: str = Field(max_length=120)


@app.put("/api/me/email")
def change_email(body: EmailIn, user=Depends(current_user)):
    err = auth.update_email(user, body.password, body.email)
    if err:
        raise HTTPException(400, err)
    db.add_audit(user["username"], "account.email_change", user["username"])
    return {"ok": True, "email": body.email.strip()}


@app.post("/api/me/password")
def change_password(body: PasswordIn, user=Depends(current_user)):
    err = auth.change_password(user["username"], body.old_password, body.new_password)
    if err:
        raise HTTPException(400, err)
    return {"ok": True}


@app.delete("/api/me/history")
def delete_history(user=Depends(current_user)):
    db.delete_sessions(user["id"])
    db.delete_aptitude_results(user["id"])
    db.delete_resume_analyses(user["id"])
    db.delete_revision(user["id"])
    db.delete_simulations(user["id"])
    return {"ok": True}


@app.delete("/api/me")
def delete_account(user=Depends(current_user)):
    if user["role"] == "admin" and db.count_admins() <= 1:
        raise HTTPException(400, "You are the only administrator. Promote another user first.")
    db.delete_user(user["id"])
    db.add_audit(user["username"], "account.delete", user["username"])
    return {"ok": True}


# ------------------------------------------------------------------ resume
@app.get("/api/categories")
def categories(user=Depends(current_user)):
    return db.list_categories()


@app.post("/api/resume/analyze")
async def resume_analyze(file: UploadFile = File(...), jd_text: str = Form(""), role: str = Form(""),
                         domain: str = Form(""), user=Depends(current_user)):
    """Job description, role and domain are all optional: the resume score needs none of them."""
    data = await read_upload(file)
    try:
        return services.analyze_and_save(user["id"], data, file.filename or "", jd_text[:20000], role[:120], domain[:120])
    except ValueError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ interview
@app.get("/api/roles")
def roles(user=Depends(current_user)):
    return services.all_roles()


@app.get("/api/company-types")
def company_types(user=Depends(current_user)):
    from modules.company_profiles import ALL, get_profile
    return [get_profile(k) for k in ALL]


@app.post("/api/adaptive/step")
def adaptive_step_endpoint(body: AdaptiveStepIn, user=Depends(current_user)):
    """Evaluate the answers so far and return the next question, chosen from the candidate's level."""
    answers = [{"id": a.id, "answer": a.answer, "speech": a.speech.model_dump() if a.speech else None} for a in body.answers]
    try:
        return services.adaptive_next(user["id"], body.role, answers, body.total, body.level or None,
                                      body.company_type or None, body.matched_skills, body.missing_skills)
    except KeyError as e:                 # KeyError is a LookupError too, so it must be caught first
        raise HTTPException(400, str(e).strip("'\""))
    except LookupError as e:
        raise HTTPException(404, str(e))


@app.get("/api/learning-path")
def learning_path(user=Depends(current_user)):
    return services.learning_path_for_user(user["id"])


@app.get("/api/preferences")
def get_preferences(user=Depends(current_user)):
    return services.get_preferences(user["id"])


@app.put("/api/preferences")
def put_preferences(body: PreferencesIn, user=Depends(current_user)):
    err = services.save_preferences(user["id"], body.feedback_detail, body.pace, body.pressure_seconds)
    if err:
        raise HTTPException(400, err)
    return services.get_preferences(user["id"])


@app.post("/api/interview/start")
def interview_start(body: InterviewStartIn, user=Depends(current_user)):
    qs, targeted = services.build_interview_questions(
        body.role, body.category, body.num_questions, body.difficulty,
        body.matched_skills, body.missing_skills, body.use_resume, body.level or None,
        body.company_type or None)
    if not qs:
        raise HTTPException(404, "No questions available for this combination.")
    from modules.interview_engine import role_source_note
    return {"role": body.role, "targeted": targeted if body.use_resume else 0,
            "source_note": role_source_note(body.role),
            "questions": [services.public_question(q) for q in qs]}


@app.post("/api/interview/submit")
def interview_submit(body: InterviewSubmitIn, user=Depends(current_user)):
    answers = [{"id": a.id, "answer": a.answer, "speech": a.speech.model_dump() if a.speech else None,
                "delay_s": a.delay_s, "time_s": a.time_s, "limit_s": a.limit_s} for a in body.answers]
    try:
        integrity = body.integrity.model_dump() if body.integrity else None
        return services.evaluate_submission(user["id"], body.role, answers, body.missing_skills, integrity)
    except KeyError as e:
        raise HTTPException(400, str(e).strip("'\""))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/sessions/{session_id}/report.pdf")
def session_report(session_id: int, user=Depends(current_user)):
    s = db.get_session(user["id"], session_id)
    if not s:
        raise HTTPException(404, "Session not found.")
    pdf = pdf_report.generate_session_pdf(s["role"], s["summary"], s["evaluations"])
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="interview_report_{session_id}.pdf"'})


@app.get("/api/report/progress.pdf")
def progress_report(user=Depends(current_user)):
    pdf = pdf_report.generate_progress_pdf(user["username"], db.get_sessions(user["id"]),
                                           db.get_aptitude_results(user["id"]))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="progress_report.pdf"'})


# ------------------------------------------------------------------ camera + voice
@app.get("/api/capabilities")
def capabilities(user=Depends(current_user)):
    return {"camera_check": proctor.PROCTOR_AVAILABLE, "voice_transcription": voice_input.VOICE_AVAILABLE,
            "code_execution": coding.execution_enabled(), "ai_coach": __import__("modules.ai_coach", fromlist=["x"]).available()}


@app.post("/api/proctor/frame")
async def proctor_frame(file: UploadFile = File(...), user=Depends(current_user)):
    """Continuous monitoring: the React app posts one small JPEG frame every few seconds."""
    if not proctor.PROCTOR_AVAILABLE:
        raise HTTPException(503, "Camera analysis is not available on this server.")
    data = await file.read()
    if len(data) > 2 * 1024 * 1024:
        raise HTTPException(413, "Frame too large.")
    try:
        return proctor.analyze_frame(data)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/proctor/check")
async def proctor_check(file: UploadFile = File(...), user=Depends(current_user)):
    if not proctor.PROCTOR_AVAILABLE:
        raise HTTPException(503, "Camera check is unavailable on this server (OpenCV missing).")
    data = await read_upload(file)
    try:
        return proctor.run_presence_check(data)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/voice/transcribe")
async def voice_transcribe(file: UploadFile = File(...), user=Depends(current_user)):
    """Returns the offline transcript (if the speech engine is installed) and the measured delivery
    metrics (pace inputs, pauses, volume). The audio is processed in memory and never stored."""
    data = await read_upload(file)
    text, error = voice_input.transcribe_audio(data)
    try:
        speech = speech_analysis.analyze_audio(data)
    except ValueError as e:
        speech, error = None, error or str(e)
    return {"text": text, "error": error, "speech": speech}


# ------------------------------------------------------------------ aptitude
@app.get("/api/aptitude/questions")
def aptitude_questions(category: str = "all", n: int = 10, user=Depends(current_user)):
    if category != "all" and category not in aptitude.get_categories():
        raise HTTPException(400, "Unknown category.")
    qs = aptitude.get_aptitude_questions(category, max(1, min(n, 30)))
    return [services.public_aptitude_question(q) for q in qs]


@app.post("/api/aptitude/submit")
def aptitude_submit(body: AptitudeSubmitIn, user=Depends(current_user)):
    try:
        return services.grade_aptitude_submission(user["id"], body.category, body.answers)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ coding
@app.get("/api/coding/problems")
def coding_problems(user=Depends(current_user)):
    keys = ("id", "title", "difficulty", "statement", "starter", "function")
    out = [{k: p[k] for k in keys} for p in coding.get_problems()]
    if not coding.execution_enabled():          # the browser runs the tests, so it needs them
        for item, p in zip(out, coding.get_problems()):
            item.update(total=len(p["tests"]), harness=coding.harness(p))
    return out


@app.post("/api/coding/result")
def coding_browser_result(body: CodeResultIn, user=Depends(current_user)):
    """Save a score computed in the student's browser. It is self-reported: practice only."""
    problem = coding.get_problem(body.problem_id)
    if not problem:
        raise HTTPException(404, "Unknown problem.")
    if coding.execution_enabled():
        raise HTTPException(400, "This server runs the tests itself. Use submit.")
    total = len(problem["tests"])
    if body.passed > total:
        raise HTTPException(400, "Invalid score.")
    db.add_aptitude_result(user["id"], "coding", body.passed, total,
                           [{"problem": problem["id"], "title": problem["title"], "run_in": "browser"}])
    return {"ok": True}


@app.post("/api/coding/submit")
def coding_submit(body: CodeSubmitIn, user=Depends(current_user)):
    problem = coding.get_problem(body.problem_id)
    if not problem:
        raise HTTPException(404, "Unknown problem.")
    outcome = coding.run_submission(problem, body.code)
    if body.save and outcome["ok"]:
        db.add_aptitude_result(user["id"], "coding", outcome["passed"], outcome["total"],
                               [{"problem": problem["id"], "title": problem["title"]}])
    return outcome


# ------------------------------------------------------------------ dashboard
@app.get("/api/dashboard")
def dashboard(user=Depends(current_user)):
    return services.dashboard(user["id"])


# ------------------------------------------------------------------ admin
@app.get("/api/admin/stats")
def admin_stats(user=Depends(admin_user)):
    return db.get_stats()


@app.get("/api/admin/users")
def admin_users(page: Optional[int] = None, user=Depends(admin_user)):
    return db.list_users() if page is None else db.page_users(page)


@app.get("/api/admin/audit")
def admin_audit(page: int = 1, user=Depends(admin_user)):
    return db.page_audit(page)


@app.put("/api/admin/users/{user_id}/role")
def admin_set_role(user_id: int, body: RoleIn, user=Depends(admin_user)):
    if user_id == user["id"]:
        raise HTTPException(400, "You cannot change your own role.")
    db.set_user_role(user_id, body.role)
    db.add_audit(user["username"], "user.role_change", f"{db.username_of(user_id)} -> {body.role}")
    return {"ok": True}


@app.delete("/api/admin/users/{user_id}")
def admin_delete_user(user_id: int, user=Depends(admin_user)):
    if user_id == user["id"]:
        raise HTTPException(400, "Use 'delete my account' to remove your own account.")
    name = db.username_of(user_id)
    db.delete_user(user_id)
    db.add_audit(user["username"], "user.delete", name)
    return {"ok": True}


@app.get("/api/admin/questions")
def admin_questions(page: Optional[int] = None, user=Depends(admin_user)):
    return db.list_questions() if page is None else db.page_questions(page)


@app.post("/api/admin/questions")
def admin_add_question(body: QuestionIn, user=Depends(admin_user)):
    if not (body.role.strip() and body.question.strip() and body.model_answer.strip()
            and any(k.strip() for k in body.keywords)):
        raise HTTPException(400, "Role, question, model answer and at least one keyword are required.")
    db.add_question(body.role, body.type, body.difficulty, body.question, body.model_answer,
                    body.keywords, created_by=user["id"])
    db.add_audit(user["username"], "question.add", body.role)
    return {"ok": True}


@app.put("/api/admin/questions/{question_id}")
def admin_update_question(question_id: int, body: QuestionIn, user=Depends(admin_user)):
    db.update_question(question_id, body.role, body.type, body.difficulty, body.question,
                       body.model_answer, body.keywords)
    db.add_audit(user["username"], "question.update", question_id)
    return {"ok": True}


@app.put("/api/admin/questions/{question_id}/active")
def admin_toggle_question(question_id: int, active: bool, user=Depends(admin_user)):
    db.set_question_active(question_id, active)
    db.add_audit(user["username"], "question.activate" if active else "question.deactivate", question_id)
    return {"ok": True}


@app.delete("/api/admin/questions/{question_id}")
def admin_delete_question(question_id: int, user=Depends(admin_user)):
    db.delete_question(question_id)
    db.add_audit(user["username"], "question.delete", question_id)
    return {"ok": True}


@app.post("/api/admin/categories")
def admin_add_category(body: CategoryIn, user=Depends(admin_user)):
    if not body.name.strip() or not body.jd_text.strip():
        raise HTTPException(400, "Name and job description are required.")
    if not db.add_category(body.name, body.jd_text):
        raise HTTPException(409, "A category with that name already exists.")
    db.add_audit(user["username"], "category.add", body.name.strip())
    return {"ok": True}


@app.delete("/api/admin/categories/{category_id}")
def admin_delete_category(category_id: int, user=Depends(admin_user)):
    db.delete_category(category_id)
    db.add_audit(user["username"], "category.delete", category_id)
    return {"ok": True}


try:                                   # fit the scoring vectorizer once at start-up, so the first answer is not slow
    from modules.interview_engine import _bank_vectorizer
    _bank_vectorizer()
except Exception:                      # never stop the server because of the warm-up
    log.warning("scoring warm-up skipped", exc_info=True)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ------------------------------------------------------------------ React app (built files)
if os.path.isdir(os.path.join(DIST, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        candidate = os.path.normpath(os.path.join(DIST, full_path))
        if full_path and candidate.startswith(DIST) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(DIST, "index.html"))
