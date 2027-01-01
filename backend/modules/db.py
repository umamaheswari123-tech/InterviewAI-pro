"""
Database layer for InterviewAI Pro (v5)
=======================================
Uses SQLAlchemy Core, so the SAME code runs on:
  * SQLite      (default, zero setup)      -> data/interviewai.db
  * PostgreSQL  (set DATABASE_URL)         -> postgresql://user:pass@host:5432/dbname
  * MySQL       (set DATABASE_URL)         -> mysql+pymysql://user:pass@host:3306/dbname

Set DATABASE_URL as an environment variable, or in .streamlit/secrets.toml:
    DATABASE_URL = "postgresql://user:pass@host:5432/dbname"

For PostgreSQL install:  pip install psycopg2-binary
For MySQL install:       pip install pymysql
"""

import json
import logging
import os
import tempfile
import time
from collections import Counter
from datetime import datetime

from sqlalchemy import (
    Column,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    delete,
    func,
    insert,
    select,
    update,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("interviewai.db")


def _default_db_path():
    """data/interviewai.db, or the system temp folder when the project folder is read-only."""
    folder = os.path.join(BASE_DIR, "data")
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
    except OSError:
        folder = tempfile.gettempdir()
        log.warning("data/ is not writable, using %s for the SQLite file", folder)
    return os.path.join(folder, "interviewai.db")


DEFAULT_DB_PATH = _default_db_path()


def _database_url():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        try:
            import streamlit as st

            url = str(st.secrets.get("DATABASE_URL", "")).strip()
        except Exception:
            url = ""
    if not url:
        url = "sqlite:///" + DEFAULT_DB_PATH
    # Be explicit about the DBAPI driver: newer SQLAlchemy versions default "postgresql://" to
    # psycopg v3, but this project documents psycopg2-binary / pymysql.
    for prefix, target in (
        ("postgres://", "postgresql+psycopg2://"),
        ("postgresql://", "postgresql+psycopg2://"),
        ("mysql://", "mysql+pymysql://"),
    ):
        if url.startswith(prefix):
            url = target + url[len(prefix) :]
            break
    return url


DATABASE_URL = _database_url()
_is_sqlite = DATABASE_URL.startswith("sqlite")

if _is_sqlite:
    os.makedirs(os.path.dirname(DEFAULT_DB_PATH), exist_ok=True)
    # timeout = how long a writer waits for another writer before "database is locked"
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 30})

    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def _sqlite_settings(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        try:
            cur.execute("PRAGMA journal_mode=WAL")  # readers do not block the writer
            cur.execute("PRAGMA busy_timeout=30000")
            cur.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            pass  # e.g. a drive that does not support WAL
        finally:
            cur.close()
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)

metadata = MetaData()

users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", String(40), unique=True, nullable=False),
    Column("email", String(120), nullable=False, default=""),
    Column("password_hash", String(300), nullable=False),
    Column("role", String(10), nullable=False, default="user"),  # 'user' | 'admin'
    Column("created_at", String(20), nullable=False),
    Column("failed_logins", Integer, nullable=False, default=0, server_default="0"),
    Column("locked_until", String(20), nullable=True),
    Column("recovery_hash", String(300), nullable=True),  # hash of the one-time recovery code
    Column("token_version", Integer, nullable=False, default=0, server_default="0"),  # bumped on every password change
)

user_prefs = Table(
    "user_prefs",
    metadata,
    Column("user_id", Integer, primary_key=True),
    Column("feedback_detail", String(10), nullable=False, default="detailed"),  # 'concise' | 'detailed'
    Column("pace", String(10), nullable=False, default="standard"),  # 'gentle' | 'standard' | 'fast'
    Column("pressure_seconds", Integer, nullable=False, default=120),
)

sessions = Table(
    "sessions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id"), nullable=False, index=True),
    Column("timestamp", String(20), nullable=False),
    Column("role", String(80), nullable=False),
    Column("summary_json", Text, nullable=False),
    Column("evaluations_json", Text, nullable=False),
)

aptitude_results = Table(
    "aptitude_results",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id"), nullable=False, index=True),
    Column("timestamp", String(20), nullable=False),
    Column("category", String(40), nullable=False),
    Column("score", Integer, nullable=False),
    Column("total", Integer, nullable=False),
    Column("details_json", Text, nullable=False),
)

resume_analyses = Table(
    "resume_analyses",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id"), nullable=False, index=True),
    Column("timestamp", String(20), nullable=False),
    Column("filename", String(200), nullable=False, default=""),
    Column("score", Integer, nullable=False),
    Column("grade", String(20), nullable=False, default=""),
    Column("target_label", String(120), nullable=False, default=""),
    Column("match_score", Float, nullable=True),
    Column("skills_count", Integer, nullable=False, default=0),
    Column("analysis_json", Text, nullable=False),
)

revision_items = Table(
    "revision_items",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id"), nullable=False, index=True),
    Column("question_id", String(40), nullable=False),
    Column("role", String(80), nullable=False, default=""),
    Column("due_at", String(20), nullable=False),
    Column("interval_days", Integer, nullable=False, default=1),
    Column("ease", Float, nullable=False, default=2.5),
    Column("reps", Integer, nullable=False, default=0),
    Column("last_score", Float, nullable=True),
    UniqueConstraint("user_id", "question_id", name="uq_revision_user_question"),
)

simulations = Table(
    "simulations",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id"), nullable=False, index=True),
    Column("timestamp", String(20), nullable=False),
    Column("result_json", Text, nullable=False),
)

custom_questions = Table(
    "custom_questions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("role", String(80), nullable=False),
    Column("type", String(20), nullable=False),  # technical | behavioral
    Column("difficulty", String(10), nullable=False),  # easy | medium | hard
    Column("question", Text, nullable=False),
    Column("model_answer", Text, nullable=False),
    Column("keywords_json", Text, nullable=False),
    Column("active", Integer, nullable=False, default=1),
    Column("created_by", Integer, nullable=True),
)

job_categories = Table(
    "job_categories",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(80), unique=True, nullable=False),
    Column("jd_text", Text, nullable=False, default=""),
)

audit_log = Table(
    "audit_log",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("timestamp", String(20), nullable=False),
    Column("actor", String(40), nullable=False),
    Column("action", String(40), nullable=False),
    Column("target", String(120), nullable=False, default=""),
)

consents = Table("review_consents", metadata, Column("user_id", Integer, primary_key=True))
ratings = Table(
    "answer_ratings",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("session_id", Integer, nullable=False, index=True),
    Column("idx", Integer, nullable=False),
    Column("rater_id", Integer, nullable=False),
    Column("score", Integer, nullable=False),
    UniqueConstraint("session_id", "idx", "rater_id", name="uq_rating"),
)
classes = Table(
    "classes",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(80), nullable=False),
    Column("code", String(12), unique=True, nullable=False),
    Column("owner_id", Integer, nullable=False, index=True),
)
class_members = Table(
    "class_members",
    metadata,
    Column("class_id", Integer, primary_key=True),
    Column("user_id", Integer, primary_key=True),
)
assignments = Table(
    "assignments",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("class_id", Integer, nullable=False, index=True),
    Column("title", String(120), nullable=False),
    Column("role", String(80), nullable=False),
    Column("created", String(20), nullable=False),
    Column("due", String(10), nullable=False),
)

email_codes = Table(
    "email_codes",
    metadata,
    Column("user_id", Integer, primary_key=True, autoincrement=False),
    Column("code_hash", String(200), nullable=False),
    Column("expires", String(40), nullable=False),
    Column("attempts", Integer, nullable=False, default=0),
)

_SEED_CATEGORIES = [
    (
        "Python Developer",
        "We are hiring a Python Developer with strong knowledge of Python, Flask or FastAPI, "
        "REST APIs, SQL, Git, and object oriented programming. Experience with data structures, "
        "algorithms, testing and Docker is a plus.",
    ),
    (
        "Data Analyst",
        "Looking for a Data Analyst skilled in Python, SQL, Excel, pandas, data visualization, "
        "statistics and Power BI or Tableau. Must communicate insights clearly.",
    ),
    (
        "ML Engineer",
        "Seeking a Machine Learning Engineer with Python, scikit-learn, pandas, numpy, NLP, "
        "deep learning, model evaluation and deployment experience. Git and SQL required.",
    ),
]


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _migrate():
    """Add columns introduced after a database was first created (lightweight migration)."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("users")}
    with engine.begin() as conn:
        if "failed_logins" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN failed_logins INTEGER NOT NULL DEFAULT 0"))
        if "locked_until" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN locked_until VARCHAR(20)"))
        if "recovery_hash" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN recovery_hash VARCHAR(300)"))
        if "token_version" not in cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"))


def _backup_corrupt_sqlite():
    """A damaged SQLite file would stop the whole app. Keep it as a backup and start a fresh one."""
    engine.dispose()
    path = DATABASE_URL.replace("sqlite:///", "", 1)
    if path and os.path.exists(path):
        backup = f"{path}.corrupt-{int(time.time())}"
        try:
            os.replace(path, backup)
            for extra in ("-wal", "-shm"):
                if os.path.exists(path + extra):
                    os.remove(path + extra)
            log.error("Database file was damaged, moved to %s and created a new one", backup)
        except OSError:
            log.exception("Could not move the damaged database file")
            raise


def init_db():
    """Create tables (if missing), migrate older databases, seed default job categories."""
    from sqlalchemy.exc import DatabaseError, OperationalError

    try:
        metadata.create_all(engine)
        _migrate()
    except OperationalError as e:
        if _is_sqlite and "not a database" not in str(e).lower() and "malformed" not in str(e).lower():
            time.sleep(0.5)  # two processes starting together: try once more
            metadata.create_all(engine)
            _migrate()
        else:
            raise
    except DatabaseError:
        if not _is_sqlite:
            raise
        _backup_corrupt_sqlite()
        metadata.create_all(engine)
        _migrate()
    _seed_job_categories()


# ---------------------------------------------------------------------------
# Job role catalog (data/job_roles.json): 30+ roles grouped by domain
# ---------------------------------------------------------------------------
_ROLES_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "job_roles.json")


def _load_role_file():
    """Read the bundled role catalog. A missing or broken file never crashes the app."""
    try:
        with open(_ROLES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [r for r in data if r.get("name") and r.get("jd_text")]
    except Exception:
        return []


def _seed_job_categories():
    """New database: add every catalog role. Old database that still holds only the 3 original,
    unchanged roles: upgrade it with the rest. Anything an admin has added, edited or deleted is
    left alone (a database with any other content is never touched)."""
    catalog = _load_role_file()
    if not catalog:
        catalog = [{"name": n, "jd_text": jd} for n, jd in _SEED_CATEGORIES]
    originals = {n: jd for n, jd in _SEED_CATEGORIES}
    with engine.begin() as conn:
        rows = conn.execute(select(job_categories.c.name, job_categories.c.jd_text)).all()
        current = {r[0]: r[1] for r in rows}
        if current and current != originals:
            return
        for r in catalog:
            if r["name"] not in current:
                conn.execute(insert(job_categories).values(name=r["name"], jd_text=r["jd_text"]))


def role_catalog():
    """name -> {domain, interview_role} for the bundled roles (admin-added roles are not in it)."""
    return {r["name"]: {"domain": r.get("domain", "Other"), "interview_role": r.get("interview_role", "")} for r in _load_role_file()}


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
def _admin_username():
    """Optional ADMIN_USERNAME (env var or secrets.toml): only that username becomes admin."""
    val = os.environ.get("ADMIN_USERNAME", "").strip()
    if not val:
        try:
            import streamlit as st

            val = str(st.secrets.get("ADMIN_USERNAME", "")).strip()
        except Exception:
            val = ""
    return val.lower()


def create_user(username, password_hash, email=""):
    """Create a user. The very first user ever registered becomes 'admin'.
    Returns the user dict, or None if the username already exists."""
    username = username.strip().lower()
    with engine.begin() as conn:
        exists = conn.execute(select(users.c.id).where(users.c.username == username)).first()
        if exists:
            return None
        count = conn.execute(select(func.count()).select_from(users)).scalar()
        admin_name = _admin_username()
        if admin_name:  # explicit admin account (recommended for public deployments)
            role = "admin" if username == admin_name else "user"
        else:  # default: the first account ever registered
            role = "admin" if count == 0 else "user"
        res = conn.execute(
            insert(users).values(
                username=username,
                email=email.strip(),
                password_hash=password_hash,
                role=role,
                created_at=_now(),
            )
        )
        uid = res.inserted_primary_key[0]
    return {"id": uid, "username": username, "email": email.strip(), "role": role}


def get_user(username):
    with engine.connect() as conn:
        row = conn.execute(select(users).where(users.c.username == username.strip().lower())).first()
    return dict(row._mapping) if row else None


def find_user_for_login(identifier):
    """Username, or an e-mail address when it contains '@'. An e-mail only matches when exactly one
    account uses it (so a shared address can never log you into someone else's account)."""
    ident = (identifier or "").strip().lower()
    if not ident:
        return None
    if "@" in ident:
        with engine.connect() as conn:
            rows = conn.execute(select(users).where(func.lower(users.c.email) == ident)).all()
        return dict(rows[0]._mapping) if len(rows) == 1 else None
    return get_user(ident)


def email_taken(email):
    ident = (email or "").strip().lower()
    if not ident:
        return False
    with engine.connect() as conn:
        return conn.execute(select(users.c.id).where(func.lower(users.c.email) == ident)).first() is not None


LOCKOUT_THRESHOLD = 5
LOCKOUT_MINUTES = 5


def get_lock_status(username):
    """Return minutes remaining if the account is locked, else 0."""
    row = get_user(username)
    if not row or not row.get("locked_until"):
        return 0
    try:
        until = datetime.strptime(row["locked_until"], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return 0
    remaining = (until - datetime.now()).total_seconds()
    return max(0, int(remaining // 60) + 1) if remaining > 0 else 0


def record_failed_login(username):
    """Increment the failure counter; lock the account after LOCKOUT_THRESHOLD failures."""
    from datetime import timedelta

    row = get_user(username)
    if not row:
        return
    failures = (row.get("failed_logins") or 0) + 1
    locked = None
    if failures >= LOCKOUT_THRESHOLD:
        locked = (datetime.now() + timedelta(minutes=LOCKOUT_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
        failures = 0
    with engine.begin() as conn:
        conn.execute(update(users).where(users.c.id == row["id"]).values(failed_logins=failures, locked_until=locked))


def reset_failed_logins(username):
    row = get_user(username)
    if row and ((row.get("failed_logins") or 0) or row.get("locked_until")):
        with engine.begin() as conn:
            conn.execute(update(users).where(users.c.id == row["id"]).values(failed_logins=0, locked_until=None))


def set_password_hash(user_id, password_hash):
    with engine.begin() as conn:
        conn.execute(delete(email_codes).where(email_codes.c.user_id == user_id))
        conn.execute(
            update(users)
            .where(users.c.id == user_id)
            .values(password_hash=password_hash, failed_logins=0, locked_until=None, token_version=users.c.token_version + 1)
        )  # signs out every other session


def list_users():
    with engine.connect() as conn:
        rows = conn.execute(
            select(users.c.id, users.c.username, users.c.email, users.c.role, users.c.created_at).order_by(users.c.id)
        ).all()
    return [dict(r._mapping) for r in rows]


def count_admins():
    with engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(users).where(users.c.role == "admin")).scalar()


def set_user_role(user_id, role):
    with engine.begin() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(role=role))


def delete_user(user_id):
    """Delete a user and ALL of their data."""
    with engine.begin() as conn:
        _delete_ratings(conn, user_id)
        owned = select(classes.c.id).where(classes.c.owner_id == user_id)
        for t in (class_members, assignments):
            conn.execute(delete(t).where(t.c.class_id.in_(owned)))
        conn.execute(delete(classes).where(classes.c.owner_id == user_id))
        conn.execute(delete(class_members).where(class_members.c.user_id == user_id))
        conn.execute(delete(consents).where(consents.c.user_id == user_id))
        conn.execute(delete(email_codes).where(email_codes.c.user_id == user_id))
        conn.execute(delete(ratings).where(ratings.c.rater_id == user_id))
        conn.execute(delete(sessions).where(sessions.c.user_id == user_id))
        conn.execute(delete(aptitude_results).where(aptitude_results.c.user_id == user_id))
        conn.execute(delete(user_prefs).where(user_prefs.c.user_id == user_id))
        for t in (resume_analyses, revision_items, simulations):
            conn.execute(delete(t).where(t.c.user_id == user_id))
        conn.execute(delete(users).where(users.c.id == user_id))


# ---------------------------------------------------------------------------
# Practice preferences (per user)
# ---------------------------------------------------------------------------
PREF_DEFAULTS = {"feedback_detail": "detailed", "pace": "standard", "pressure_seconds": 120}


def get_prefs(user_id):
    with engine.connect() as conn:
        row = conn.execute(select(user_prefs).where(user_prefs.c.user_id == user_id)).mappings().first()
    return {k: row[k] for k in PREF_DEFAULTS} if row else dict(PREF_DEFAULTS)


def set_prefs(user_id, feedback_detail, pace, pressure_seconds):
    values = {"feedback_detail": feedback_detail, "pace": pace, "pressure_seconds": int(pressure_seconds)}
    with engine.begin() as conn:
        exists = conn.execute(select(user_prefs.c.user_id).where(user_prefs.c.user_id == user_id)).first()
        if exists:
            conn.execute(update(user_prefs).where(user_prefs.c.user_id == user_id).values(**values))
        else:
            conn.execute(insert(user_prefs).values(user_id=user_id, **values))


# ---------------------------------------------------------------------------
# Interview sessions (per user)
# ---------------------------------------------------------------------------
def add_session(user_id, role, summary, evaluations):
    with engine.begin() as conn:
        conn.execute(
            insert(sessions).values(
                user_id=user_id,
                timestamp=_now(),
                role=role,
                summary_json=json.dumps(summary, default=str),
                evaluations_json=json.dumps(evaluations, default=str),
            )
        )


def get_sessions(user_id):
    with engine.connect() as conn:
        rows = conn.execute(select(sessions).where(sessions.c.user_id == user_id).order_by(sessions.c.id)).all()
    out = []
    for r in rows:
        m = r._mapping
        out.append(
            {
                "id": m["id"],
                "timestamp": m["timestamp"],
                "role": m["role"],
                "summary": json.loads(m["summary_json"]),
                "evaluations": json.loads(m["evaluations_json"]),
            }
        )
    return out


def get_session(user_id, session_id):
    with engine.connect() as conn:
        r = conn.execute(select(sessions).where((sessions.c.user_id == user_id) & (sessions.c.id == session_id))).first()
    if not r:
        return None
    m = r._mapping
    return {
        "id": m["id"],
        "timestamp": m["timestamp"],
        "role": m["role"],
        "summary": json.loads(m["summary_json"]),
        "evaluations": json.loads(m["evaluations_json"]),
    }


def add_session_returning_id(user_id, role, summary, evaluations):
    with engine.begin() as conn:
        res = conn.execute(
            insert(sessions).values(
                user_id=user_id,
                timestamp=_now(),
                role=role,
                summary_json=json.dumps(summary, default=str),
                evaluations_json=json.dumps(evaluations, default=str),
            )
        )
        return res.inserted_primary_key[0]


def delete_sessions(user_id):
    with engine.begin() as conn:
        _delete_ratings(conn, user_id)
        conn.execute(delete(sessions).where(sessions.c.user_id == user_id))


# ---------------------------------------------------------------------------
# Aptitude results (per user)
# ---------------------------------------------------------------------------
def add_aptitude_result(user_id, category, score, total, details):
    with engine.begin() as conn:
        conn.execute(
            insert(aptitude_results).values(
                user_id=user_id,
                timestamp=_now(),
                category=category,
                score=score,
                total=total,
                details_json=json.dumps(details, default=str),
            )
        )


def get_aptitude_results(user_id):
    with engine.connect() as conn:
        rows = conn.execute(select(aptitude_results).where(aptitude_results.c.user_id == user_id).order_by(aptitude_results.c.id)).all()
    out = []
    for r in rows:
        m = r._mapping
        out.append(
            {
                "id": m["id"],
                "timestamp": m["timestamp"],
                "category": m["category"],
                "score": m["score"],
                "total": m["total"],
                "percent": round(100 * m["score"] / m["total"], 1) if m["total"] else 0.0,
            }
        )
    return out


def delete_aptitude_results(user_id):
    with engine.begin() as conn:
        conn.execute(delete(aptitude_results).where(aptitude_results.c.user_id == user_id))


# ---------------------------------------------------------------------------
# Custom interview questions (managed by admin)
# ---------------------------------------------------------------------------
def add_question(role, qtype, difficulty, question, model_answer, keywords, created_by=None, active=1):
    with engine.begin() as conn:
        conn.execute(
            insert(custom_questions).values(
                role=role.strip(),
                type=qtype,
                difficulty=difficulty,
                question=question.strip(),
                model_answer=model_answer.strip(),
                keywords_json=json.dumps([k.strip() for k in keywords if k.strip()]),
                active=active,
                created_by=created_by,
            )
        )


def list_questions():
    with engine.connect() as conn:
        rows = conn.execute(select(custom_questions).order_by(custom_questions.c.id)).all()
    out = []
    for r in rows:
        m = dict(r._mapping)
        m["keywords"] = json.loads(m.pop("keywords_json"))
        out.append(m)
    return out


def update_question(question_id, role, qtype, difficulty, question, model_answer, keywords):
    with engine.begin() as conn:
        conn.execute(
            update(custom_questions)
            .where(custom_questions.c.id == question_id)
            .values(
                role=role.strip(),
                type=qtype,
                difficulty=difficulty,
                question=question.strip(),
                model_answer=model_answer.strip(),
                keywords_json=json.dumps([k.strip() for k in keywords if k.strip()]),
            )
        )


def set_question_active(question_id, active):
    with engine.begin() as conn:
        conn.execute(update(custom_questions).where(custom_questions.c.id == question_id).values(active=1 if active else 0))


def delete_question(question_id):
    with engine.begin() as conn:
        conn.execute(delete(custom_questions).where(custom_questions.c.id == question_id))


def get_custom_questions(role=None, category="all", difficulty="all"):
    """Active custom questions, shaped like the built-in question bank entries."""
    out = []
    for q in list_questions():
        if not q["active"]:
            continue
        if role and q["role"].lower() != role.lower():
            continue
        if category not in (None, "all") and q["type"] != category:
            continue
        if difficulty not in (None, "all") and q["difficulty"] != difficulty:
            continue
        out.append(
            {
                "id": f"custom_{q['id']}",
                "role": q["role"],
                "type": q["type"],
                "difficulty": q["difficulty"],
                "question": q["question"],
                "model_answer": q["model_answer"],
                "keywords": q["keywords"],
            }
        )
    return out


def custom_roles():
    return sorted({q["role"] for q in list_questions() if q["active"]})


# ---------------------------------------------------------------------------
# Job categories (managed by admin)
# ---------------------------------------------------------------------------
def list_categories():
    """Job roles with their domain (for grouping) and the interview role to practise for it."""
    with engine.connect() as conn:
        rows = conn.execute(select(job_categories).order_by(job_categories.c.name)).all()
    catalog = role_catalog()
    out = []
    for r in rows:
        d = dict(r._mapping)
        meta = catalog.get(d["name"], {})
        d["domain"] = meta.get("domain", "Other")
        d["interview_role"] = meta.get("interview_role", "")
        out.append(d)
    return out


def add_category(name, jd_text):
    name = name.strip()
    with engine.begin() as conn:
        exists = conn.execute(select(job_categories.c.id).where(job_categories.c.name == name)).first()
        if exists:
            return False
        conn.execute(insert(job_categories).values(name=name, jd_text=jd_text.strip()))
    return True


def delete_category(category_id):
    with engine.begin() as conn:
        conn.execute(delete(job_categories).where(job_categories.c.id == category_id))


# ---------------------------------------------------------------------------
# System statistics (admin "system performance" view)
# ---------------------------------------------------------------------------
def get_stats():
    with engine.connect() as conn:
        n_users = conn.execute(select(func.count()).select_from(users)).scalar()
        n_sessions = conn.execute(select(func.count()).select_from(sessions)).scalar()
        n_apt = conn.execute(select(func.count()).select_from(aptitude_results).where(aptitude_results.c.category != "coding")).scalar()
        n_code = conn.execute(select(func.count()).select_from(aptitude_results).where(aptitude_results.c.category == "coding")).scalar()
        n_custom = conn.execute(select(func.count()).select_from(custom_questions)).scalar()
        rows = conn.execute(select(sessions.c.timestamp, sessions.c.role, sessions.c.summary_json)).all()
        apt_rows = conn.execute(
            select(aptitude_results.c.score, aptitude_results.c.total).where(aptitude_results.c.category != "coding")
        ).all()

    per_day, per_role, scores = Counter(), Counter(), []
    for ts, role, sj in rows:
        per_day[ts[:10]] += 1
        per_role[role] += 1
        try:
            scores.append(float(json.loads(sj).get("avg_overall_score", 0)))
        except Exception:
            pass
    apt_pcts = [100 * s / t for s, t in apt_rows if t]
    db_size_kb = None
    if _is_sqlite and os.path.exists(DEFAULT_DB_PATH):
        db_size_kb = round(os.path.getsize(DEFAULT_DB_PATH) / 1024, 1)

    return {
        "users": n_users,
        "sessions": n_sessions,
        "aptitude_attempts": n_apt,
        "coding_attempts": n_code,
        "custom_questions": n_custom,
        "avg_interview_score": round(sum(scores) / len(scores), 1) if scores else 0.0,
        "avg_aptitude_percent": round(sum(apt_pcts) / len(apt_pcts), 1) if apt_pcts else 0.0,
        "sessions_per_day": dict(sorted(per_day.items())),
        "sessions_per_role": dict(per_role),
        "database": "SQLite" if _is_sqlite else engine.dialect.name,
        "db_size_kb": db_size_kb,
    }


# ---------------------------------------------------------------------------
# Recovery code, resume history, revision queue, simulations, admin analytics
# ---------------------------------------------------------------------------
def set_recovery_hash(user_id, code_hash):
    with engine.begin() as conn:
        conn.execute(update(users).where(users.c.id == user_id).values(recovery_hash=code_hash))


def save_resume_analysis(user_id, filename, out):
    """Store one resume analysis (the full result is kept so the PDF report can be rebuilt later).
    Only the newest 40 per user are kept."""
    rs, res = out["resume_score"], out.get("result")
    out = json.loads(json.dumps(out))  # work on a copy
    if isinstance(out.get("ats_preview"), dict):
        out["ats_preview"].pop("excerpt", None)  # the extracted resume text is shown once and never stored
    with engine.begin() as conn:
        r = conn.execute(
            insert(resume_analyses).values(
                user_id=user_id,
                timestamp=_now(),
                filename=(filename or "")[:200],
                score=int(rs["score"]),
                grade=rs["grade"],
                target_label=(out["target"]["label"] if out.get("target") else "")[:120],
                match_score=(float(res["final_score"]) if res else None),
                skills_count=len(out.get("resume_skills", [])),
                analysis_json=json.dumps(out),
            )
        )
        new_id = r.inserted_primary_key[0]
        old = conn.execute(
            select(resume_analyses.c.id).where(resume_analyses.c.user_id == user_id).order_by(resume_analyses.c.id.desc()).offset(40)
        ).all()
        if old:
            conn.execute(delete(resume_analyses).where(resume_analyses.c.id.in_([o[0] for o in old])))
    return new_id


def list_resume_analyses(user_id):
    with engine.connect() as conn:
        rows = conn.execute(
            select(
                resume_analyses.c.id,
                resume_analyses.c.timestamp,
                resume_analyses.c.filename,
                resume_analyses.c.score,
                resume_analyses.c.grade,
                resume_analyses.c.target_label,
                resume_analyses.c.match_score,
                resume_analyses.c.skills_count,
            )
            .where(resume_analyses.c.user_id == user_id)
            .order_by(resume_analyses.c.id)
        ).all()
    return [dict(r._mapping) for r in rows]


def get_resume_analysis(user_id, analysis_id):
    with engine.connect() as conn:
        r = conn.execute(select(resume_analyses).where(resume_analyses.c.user_id == user_id, resume_analyses.c.id == analysis_id)).first()
    if not r:
        return None
    m = r._mapping
    return {"id": m["id"], "timestamp": m["timestamp"], "filename": m["filename"], "analysis": json.loads(m["analysis_json"])}


def delete_resume_analyses(user_id):
    with engine.begin() as conn:
        conn.execute(delete(resume_analyses).where(resume_analyses.c.user_id == user_id))


def revision_get(user_id, question_id):
    with engine.connect() as conn:
        r = conn.execute(
            select(revision_items).where(revision_items.c.user_id == user_id, revision_items.c.question_id == question_id)
        ).first()
    return dict(r._mapping) if r else None


def revision_save(user_id, question_id, role, due_at, interval_days, ease, reps, last_score):
    vals = dict(
        role=role[:80], due_at=due_at, interval_days=int(interval_days), ease=float(ease), reps=int(reps), last_score=float(last_score)
    )
    with engine.begin() as conn:
        n = conn.execute(
            update(revision_items).where(revision_items.c.user_id == user_id, revision_items.c.question_id == question_id).values(**vals)
        ).rowcount
        if not n:
            conn.execute(insert(revision_items).values(user_id=user_id, question_id=question_id, **vals))


def revision_delete(user_id, question_id):
    with engine.begin() as conn:
        conn.execute(delete(revision_items).where(revision_items.c.user_id == user_id, revision_items.c.question_id == question_id))


def revision_due(user_id, now_str, limit=10):
    with engine.connect() as conn:
        rows = conn.execute(
            select(revision_items)
            .where(revision_items.c.user_id == user_id, revision_items.c.due_at <= now_str)
            .order_by(revision_items.c.due_at)
            .limit(limit)
        ).all()
    return [dict(r._mapping) for r in rows]


def revision_counts(user_id, now_str):
    with engine.connect() as conn:
        total = conn.execute(select(func.count()).select_from(revision_items).where(revision_items.c.user_id == user_id)).scalar()
        due = conn.execute(
            select(func.count()).select_from(revision_items).where(revision_items.c.user_id == user_id, revision_items.c.due_at <= now_str)
        ).scalar()
    return {"total": total, "due": due}


def delete_revision(user_id):
    with engine.begin() as conn:
        conn.execute(delete(revision_items).where(revision_items.c.user_id == user_id))


def save_simulation(user_id, result):
    with engine.begin() as conn:
        conn.execute(insert(simulations).values(user_id=user_id, timestamp=_now(), result_json=json.dumps(result)))


def list_simulations(user_id):
    with engine.connect() as conn:
        rows = conn.execute(select(simulations).where(simulations.c.user_id == user_id).order_by(simulations.c.id)).all()
    return [{"id": r._mapping["id"], "timestamp": r._mapping["timestamp"], **json.loads(r._mapping["result_json"])} for r in rows]


def delete_simulations(user_id):
    with engine.begin() as conn:
        conn.execute(delete(simulations).where(simulations.c.user_id == user_id))


def role_analytics():
    """Admin view: attempts and scores per role, plus the questions learners find hardest."""
    with engine.connect() as conn:
        rows = conn.execute(select(sessions.c.role, sessions.c.summary_json, sessions.c.evaluations_json)).all()
    per_role, per_q = {}, {}
    for role, sj, ej in rows:
        try:
            summ = json.loads(sj)
            if summ.get("answered", 1) == 0:
                continue  # a blank submit says nothing about the learner
            score = float(summ.get("avg_overall_score", 0))
            evs = json.loads(ej)
        except Exception:
            continue
        d = per_role.setdefault(role, {"attempts": 0, "scores": []})
        d["attempts"] += 1
        d["scores"].append(score)
        for ev in evs:
            qtext = (ev.get("question") or "")[:120]
            if qtext:
                per_q.setdefault((role, qtext), []).append(float(ev.get("overall_score", 0)))
    roles = [
        {
            "role": r,
            "attempts": d["attempts"],
            "avg_score": round(sum(d["scores"]) / len(d["scores"]), 1),
            "best": round(max(d["scores"]), 1),
            "worst": round(min(d["scores"]), 1),
        }
        for r, d in per_role.items()
    ]
    roles.sort(key=lambda x: -x["attempts"])
    hard = [
        {"role": r, "question": q, "attempts": len(v), "avg_score": round(sum(v) / len(v), 1)} for (r, q), v in per_q.items() if len(v) >= 2
    ]
    hard.sort(key=lambda x: x["avg_score"])
    return {"roles": roles, "hardest_questions": hard[:10]}


# ---------------------------------------------------------------------------
# Audit log (who did what) and paging
# ---------------------------------------------------------------------------
def add_audit(actor, action, target=""):
    """Record an account or admin action. A logging failure must never break the action itself."""
    try:
        with engine.begin() as conn:
            conn.execute(
                insert(audit_log).values(timestamp=_now(), actor=str(actor)[:40], action=str(action)[:40], target=str(target)[:120])
            )
    except Exception:
        log.exception("Could not write the audit log (%s)", action)


def _page(table, columns, order, page, size):
    """One page of rows. A page number outside the range is moved to the nearest valid page."""
    with engine.connect() as conn:
        total = conn.execute(select(func.count()).select_from(table)).scalar() or 0
        pages = max(1, (total + size - 1) // size)
        page = min(max(1, page), pages)
        rows = conn.execute(select(*columns).order_by(order).limit(size).offset((page - 1) * size)).all()
    return {"items": [dict(r._mapping) for r in rows], "total": total, "page": page, "pages": pages}


def page_users(page, size=25):
    c = users.c
    return _page(users, (c.id, c.username, c.email, c.role, c.created_at), c.id, page, size)


def page_questions(page, size=25):
    out = _page(custom_questions, tuple(custom_questions.c), custom_questions.c.id, page, size)
    for q in out["items"]:
        q["keywords"] = json.loads(q.pop("keywords_json"))
    return out


def page_audit(page, size=25):
    return _page(audit_log, tuple(audit_log.c), audit_log.c.id.desc(), page, size)


def username_of(user_id):
    with engine.connect() as conn:
        return conn.execute(select(users.c.username).where(users.c.id == user_id)).scalar() or f"id {user_id}"


def _delete_ratings(conn, user_id):
    """Ratings belong to a session. Remove them with it, so a reused id can never inherit them."""
    mine = select(sessions.c.id).where(sessions.c.user_id == user_id)
    conn.execute(delete(ratings).where(ratings.c.session_id.in_(mine)))


def has_consent(user_id):
    with engine.connect() as conn:
        return conn.execute(select(consents).where(consents.c.user_id == user_id)).first() is not None


def forget_answer_texts(user_id):
    """Used when a user withdraws review consent: remove the stored answer text and its ratings."""
    with engine.begin() as conn:
        _delete_ratings(conn, user_id)
        rows = conn.execute(select(sessions.c.id, sessions.c.evaluations_json).where(sessions.c.user_id == user_id)).all()
        for sid, raw in rows:
            evs = json.loads(raw)
            if any("answer_text" in e for e in evs):
                for e in evs:
                    e.pop("answer_text", None)
                conn.execute(update(sessions).where(sessions.c.id == sid).values(evaluations_json=json.dumps(evs)))


def set_email(user_id, email):
    with engine.begin() as conn:
        conn.execute(delete(email_codes).where(email_codes.c.user_id == user_id))
        conn.execute(update(users).where(users.c.id == user_id).values(email=email))


def save_email_code(user_id, code_hash, expires):
    with engine.begin() as conn:
        conn.execute(delete(email_codes).where(email_codes.c.user_id == user_id))
        conn.execute(insert(email_codes).values(user_id=user_id, code_hash=code_hash, expires=expires, attempts=0))


def use_email_code_try(user_id, limit):
    """Count one attempt and return the pending code, or None if there is none or no attempts are left."""
    with engine.begin() as conn:
        counted = conn.execute(
            update(email_codes)
            .where(email_codes.c.user_id == user_id, email_codes.c.attempts < limit)
            .values(attempts=email_codes.c.attempts + 1)
        ).rowcount
        if not counted:
            return None
        row = conn.execute(select(email_codes).where(email_codes.c.user_id == user_id)).first()
        return dict(row._mapping) if row else None


def delete_email_code(user_id):
    with engine.begin() as conn:
        return conn.execute(delete(email_codes).where(email_codes.c.user_id == user_id)).rowcount == 1
