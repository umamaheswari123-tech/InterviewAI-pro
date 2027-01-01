"""
InterviewAI Pro v5 — AI-Powered Mock Interview & Resume Analysis Platform
==========================================================================
Final Year Major Project

What is new in v5 (to match the submitted title form + abstract):
  * User registration & login (hashed passwords), per-user data isolation
  * Database storage (SQLite by default; PostgreSQL/MySQL via DATABASE_URL)
  * Admin module: manage questions, users, job categories, system statistics
  * Aptitude round (quantitative / logical / verbal) with auto-grading
  * Coding round: Python problems graded against test cases
  * spaCy-based education / organisation detection in the Resume Analyzer
  * Resume analysis now FEEDS the mock interview (resume-targeted questions)
  * Practice topics + learning resources after every interview
  * Dashboard shows consistently missed concepts and aptitude progress

Modules:
  1. Resume Analyzer       -> Resume vs Job Description skill-gap matching
  2. AI Mock Interview     -> Role-based Q&A with relevance, keyword coverage,
                               confidence-proxy and clarity scoring (+ optional voice)
  3. Integrity Check       -> Offline webcam snapshot presence check (OpenCV)
  4. Aptitude Round        -> Auto-graded MCQs
  5. Coding Round          -> Python problems, auto-graded against test cases
  6. Progress Dashboard    -> History, trends, weak areas, PDF/CSV export
  7. Admin Panel           -> Questions, users, job categories, system stats
"""

import hashlib
import time
from datetime import datetime

import pandas as pd
import os
import sys

# the shared logic lives in <project>/backend (modules/, data/): make it importable wherever the app is started from
_BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "backend")
if os.path.isdir(_BACKEND) and _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import streamlit as st

from modules import db, auth, services, speech_analysis
from modules.interview_engine import evaluate_answer, summarize_session
from modules.proctor import analyze_frame, integrity_summary, PROCTOR_AVAILABLE
from modules.voice_input import transcribe_audio, VOICE_AVAILABLE
from modules.pdf_report import generate_session_pdf, generate_progress_pdf
from modules.interview_engine import _bank_vectorizer
from modules.company_profiles import ALL as COMPANY_PROFILES, NOTE as COMPANY_NOTE

try:
    _bank_vectorizer()  # fit once per server process so the first answer is scored quickly
except Exception:
    pass
from modules.resources import get_resources, practice_topics, aggregate_missed
from modules import aptitude, coding

st.set_page_config(page_title="InterviewAI Pro", page_icon="🎯", layout="wide")


@st.cache_resource
def _init_database():
    db.init_db()
    return True


_init_database()

# ---------------------------------------------------------------------------
# Session-state defaults
# ---------------------------------------------------------------------------
defaults = {
    "user": None,
    "interview_questions": [],
    "interview_answers": {},
    "interview_role": None,
    "interview_submitted": False,
    "attempt_id": 0,
    "interview_start_time": None,
    "proctor_checked": False,
    "camera_consent": False,
    "voice_consent": False,
    "integrity_flags": {},
    "integrity_done": {},
    "integrity_result": None,
    "resume_matched": [],
    "resume_missing": [],
    "resume_analyzed": False,
    "resume_level": None,
    "interview_targeted": 0,
    "apt_questions": [],
    "apt_attempt": 0,
    "apt_result": None,
    "code_results": {},
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ---------------------------------------------------------------------------
# AUTH GATE — nothing below runs until the user is logged in
# ---------------------------------------------------------------------------
def render_auth():
    st.title("🎯 InterviewAI Pro")
    st.caption("Personalized Mock Interviews, Resume Analysis & AI-Powered Practice")
    tab_login, tab_register = st.tabs(["🔑 Login", "📝 Register"])

    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Username or email", max_chars=120)
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", type="primary")
        if submitted:
            user, err = auth.login_with_status(username, password)
            if user:
                st.session_state.user = user
                st.rerun()
            else:
                st.error(err)

    with tab_register:
        with st.form("register_form"):
            r_user = st.text_input("Choose a username", max_chars=40, help="3-30 characters: letters, numbers, . _ -")
            r_email = st.text_input("Email", max_chars=120)
            r_pass = st.text_input("Password (min 8 characters, letters + numbers)", type="password", max_chars=128)
            r_conf = st.text_input("Confirm password", type="password", max_chars=128)
            r_submit = st.form_submit_button("Create account", type="primary")
        if r_submit:
            user, err = (
                (None, "Email is required.")
                if auth.email_required() and not r_email.strip()
                else auth.register(r_user, r_pass, r_conf, r_email)
            )
            if err:
                st.error(err)
            else:
                st.session_state.pending_recovery = user.pop("recovery_code", None)
                st.session_state.user = user
                if user["role"] == "admin":
                    st.toast("You are the first user, so your account is the Administrator.")
                st.rerun()

    with st.expander("Forgot your password?"):
        st.caption("Use the recovery code that was shown when you registered. The app does not need your e-mail.")
        f_user = st.text_input("Username", key="forgot_user", max_chars=40)
        f_code = st.text_input("Recovery code", key="forgot_code", max_chars=40, placeholder="XXXX-XXXX-XXXX")
        f_pass = st.text_input("New password (min 8 characters, letters + numbers)", key="forgot_pass", type="password", max_chars=128)
        if st.button("Reset password", key="forgot_btn"):
            new_code, err = auth.reset_password_with_code(f_user, f_code, f_pass)
            if err:
                st.error(err)
            else:
                st.success("Password changed. Log in with the new password.")
                st.warning("Your NEW recovery code (shown once, the old one no longer works):")
                st.code(new_code)

    st.caption("Your password is stored only as a salted PBKDF2 hash. Your interview history is visible only to your own account.")


if st.session_state.user is None:
    render_auth()
    st.stop()

user = st.session_state.user

if st.session_state.get("pending_recovery"):
    st.title("🔑 Save your recovery code")
    st.write(
        "If you forget your password, this code is the **only way** to reset it (the app does not need your e-mail). It is shown once."
    )
    st.code(st.session_state.pending_recovery)
    saved = st.checkbox("I have saved my recovery code")
    if st.button("Continue to the app", type="primary", disabled=not saved):
        st.session_state.pending_recovery = None
        st.rerun()
    st.stop()
is_admin = user["role"] == "admin"

# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------
st.sidebar.title("🎯 InterviewAI Pro")
st.sidebar.caption("Personalized Mock Interviews, Resume Analysis & AI-Powered Practice")
st.sidebar.write(f"👤 **{user['username']}** ({user['role']})")
if st.sidebar.button("Logout"):
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.rerun()

# order follows the groups: Prepare (resume, aptitude, coding) -> Interview (mock, adaptive) -> Progress -> Admin
pages = [
    "🏠 Home",
    "📄 Resume Analyzer",
    "🧮 Aptitude Round",
    "💻 Coding Round",
    "🎤 Mock Interview",
    "🎯 Adaptive Interview",
    "📊 Progress Dashboard",
]
if is_admin:
    pages.append("🛠️ Admin Panel")
st.sidebar.caption("Prepare: Resume, Aptitude, Coding · Interview: Mock, Adaptive · Progress: Dashboard")
page = st.sidebar.radio("Navigate", pages, key="nav_page")


def go_to(target, role=None):
    """Button callback: open another page (optionally with a preselected interview role)."""
    st.session_state["nav_page"] = target
    if role:
        st.session_state["mock_role"] = role
        st.session_state["ad_role"] = role


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def all_roles():
    return services.all_roles()


def build_interview_questions(role, category, num_q, difficulty, use_resume, company_type=None):
    """Built-in bank + admin-added questions; optionally ranked by the resume analysis and company."""
    return services.build_interview_questions(
        role,
        category,
        num_q,
        difficulty,
        st.session_state.resume_matched,
        st.session_state.resume_missing,
        use_resume,
        st.session_state.resume_level,
        company_type,
    )


COMPANY_CHOICES = {"": "Any company"} | {
    k: ("Company type: " if v["kind"] == "type" else "") + v["name"] for k, v in COMPANY_PROFILES.items()
}


def company_selector(key):
    """Select box for the target company, plus what that employer usually looks for."""
    choice = st.selectbox("Target company (optional)", list(COMPANY_CHOICES), format_func=COMPANY_CHOICES.get, key=key)
    if choice:
        p = COMPANY_PROFILES[choice]
        with st.expander(f"🏢 What {p['name']} usually looks for", expanded=False):
            st.write("**Typical rounds:** " + " → ".join(p["rounds"]))
            for x in p["looks_for"]:
                st.write(f"- {x}")
            st.write("**How to prepare:**")
            for x in p["tips"]:
                st.write(f"- {x}")
            for src in p.get("sources", []):
                st.markdown(f"Source: [{src['title']}]({src['url']})")
            st.caption(p.get("verified", COMPANY_NOTE))
    return choice or None


def user_prefs():
    """The signed-in user's saved practice preferences."""
    return services.get_preferences(st.session_state.user["id"]) if st.session_state.get("user") else dict(db.PREF_DEFAULTS)


def shown_feedback(items):
    return items[:3] if user_prefs()["feedback_detail"] == "concise" else items


def show_resources(topics):
    for t in topics:
        links = get_resources(t)
        text = " · ".join(f"[{r['title']}]({r['url']})" for r in links)
        st.markdown(f"- **{t}** → {text}")


def _apply_jd_template():
    choice = st.session_state.get("jd_template")
    if choice and choice != "— none —":
        for c in db.list_categories():
            if c["name"] == choice:
                st.session_state["jd_text_area"] = c["jd_text"]
                break


def page_is_insecure():
    """True when the page was opened through a plain-http network address (for example http://10.0.0.5:8501).
    Browsers block the camera and microphone there and show no permission pop-up. localhost and https are fine."""
    try:
        headers = st.context.headers
        host = (
            (headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            if ":" in (headers.get("Host") or "")
            else (headers.get("Host") or "").lower()
        )
        proto = (headers.get("X-Forwarded-Proto") or "").lower()
    except Exception:
        return False
    if proto == "https" or not host:
        return False
    return host not in ("localhost", "127.0.0.1", "::1")


def secure_page_notice():
    if page_is_insecure():
        st.error(
            "⚠️ This page is **not secure**, so the browser blocks the camera and microphone and shows no permission "
            "pop-up. Close this tab and open **http://localhost:8501** instead (not the 'Network URL' with numbers). "
            "After deployment the https:// address works normally."
        )
    else:
        st.caption("🔒 Camera and microphone work on http://localhost:8501 or on an https:// address.")


def camera_setup_card(key):
    """Camera section on the setup screens: one clear checkbox, plus an optional test photo so the
    candidate can see the camera works and that they are centred BEFORE the interview starts."""
    with st.container(border=True):
        st.markdown("**📷 Camera (optional)**")
        if not PROCTOR_AVAILABLE:
            st.warning(
                "Camera checking is unavailable on this install (OpenCV is missing or too new). Fix: "
                "pip uninstall -y opencv-python opencv-contrib-python opencv-python-headless, then "
                'pip install "opencv-python-headless<5". The rest of the interview works normally.'
            )
            return
        st.session_state.camera_consent = st.checkbox(
            "Use my camera: take camera checkpoint photos under each question (analysed in memory, never saved)",
            value=st.session_state.camera_consent,
            key=key,
        )
        if st.session_state.camera_consent:
            secure_page_notice()
            st.caption(
                "Your browser will ask for permission: click **Allow**. If no picture appears, click the lock "
                "icon in the address bar, allow the camera, and refresh. Close Zoom/Teams if the camera is busy."
            )
            test = st.camera_input("Test your camera (optional): take a photo to check your position", key=key + "_test")
            if test is not None:
                try:
                    res = analyze_frame(test.getvalue())
                    shown = st.success if res["severity"] == "ok" else st.warning if res["severity"] in ("warning", "info") else st.error
                    shown(res["message"] if res["flags"] else "Looking good: your face is visible. You are ready to start.")
                except Exception as e:
                    st.warning(f"Could not process the test photo: {e}")
        else:
            st.caption(
                "Turn this on to get eye-contact, posture and integrity feedback. Live every-few-seconds monitoring "
                "with a continuous preview is in the React web app."
            )


# ---------------------------------------------------------------------------
# HOME
# ---------------------------------------------------------------------------
if page == "🏠 Home":
    st.title(f"Welcome, {user['username']}! 👋")
    st.write("Practise interviews, find your skill gaps and track your progress, all in one place.")

    st.markdown("#### Start here in 3 steps")
    s1, s2, s3 = st.columns(3)
    with s1.container(border=True):
        st.markdown("**1. Analyze your resume**")
        st.caption("Pick a job role and upload your resume.")
        st.button("📄 Open Resume Analyzer", key="home_s1", on_click=go_to, args=("📄 Resume Analyzer",), type="primary")
    with s2.container(border=True):
        st.markdown("**2. Practise an interview**")
        st.caption("Camera and voice are optional.")
        st.button("🎤 Open Mock Interview", key="home_s2", on_click=go_to, args=("🎤 Mock Interview",))
    with s3.container(border=True):
        st.markdown("**3. Check your progress**")
        st.caption("See what to improve next.")
        st.button("📊 Open Dashboard", key="home_s3", on_click=go_to, args=("📊 Progress Dashboard",))

    st.markdown("#### Everything you can do")
    cards = [
        ("📄 Resume Analyzer", "Match your resume to 30+ job roles and see missing skills.", "📄 Resume Analyzer"),
        ("🎯 Adaptive Interview", "Questions get harder or easier as your level changes.", "🎯 Adaptive Interview"),
        ("🧮 Aptitude Round", "Quantitative, logical and verbal MCQs with instant grading.", "🧮 Aptitude Round"),
        ("💻 Coding Round", "Python problems graded against test cases.", "💻 Coding Round"),
    ]
    for row in (cards[:2], cards[2:]):
        for col, (title, text, target) in zip(st.columns(2), row):
            with col.container(border=True):
                st.markdown(f"**{title}**")
                st.caption(text)
                st.button("Open", key=f"home_card_{target}", on_click=go_to, args=(target,))

    with st.expander("How are my answers scored?"):
        st.markdown(
            "Each answer is scored on relevance (TF-IDF similarity to a model answer), concept coverage, confidence, "
            "clarity and, for voice answers, communication (pace, pauses, volume). Resume matching blends skill overlap "
            "with TF-IDF text similarity. Every score is explainable and works offline (TF-IDF, skill taxonomy, OpenCV, "
            "PocketSphinx), with no paid API. These are practice scores, not a prediction of a real hiring decision."
        )
    with st.expander("What does the camera do, and what are the limits?"):
        st.info(
            "In this Streamlit app the integrity check takes a camera checkpoint photo for each question (continuous "
            "every-few-seconds monitoring and tab-switch detection are in the FastAPI + React web app). Neither detects "
            "phones or second screens. Photos are analysed in memory and never saved. Voice input uses an offline speech "
            "engine (PocketSphinx); accuracy is moderate, so the transcript is always editable before submitting."
        )
    if is_admin:
        with st.expander("🛠️ Admin Panel"):
            st.write("Manage interview questions, users, job categories and view system statistics.")

# ---------------------------------------------------------------------------
# RESUME ANALYZER
# ---------------------------------------------------------------------------
elif page == "📄 Resume Analyzer":
    st.title("📄 Resume Analyzer")
    st.write(
        "Upload your resume to get a **resume score** (no job information needed). Choosing a job domain, role or "
        "description is optional: add one to also see how well you match it."
    )

    uploaded_file = st.file_uploader("Upload Resume (PDF / DOCX / TXT)", type=["pdf", "docx", "txt"])

    st.markdown("##### 🎯 Target job (optional)")
    categories = db.list_categories()
    domain = "All domains"
    chosen = None
    if categories:
        domains = sorted({c["domain"] for c in categories}, key=lambda d: (d == "Other", d))
        st.caption(
            f"{len(categories)} roles in {len(domains)} domains. Leave everything empty to get only your resume score. "
            "A pasted job description is used first, then the role, then the domain."
        )
        d1, d2 = st.columns(2)
        domain = d1.selectbox(
            f"Job domain ({len(categories)} roles in {len(domains)} groups)",
            ["All domains"] + domains,
            key="jd_domain",
            on_change=lambda: st.session_state.update(jd_template="— none —"),
        )
        in_domain = [c for c in categories if domain == "All domains" or c["domain"] == domain]
        with d2:
            st.selectbox(
                "Job category template (optional — fills the box below, you can still edit it)",
                ["— none —"] + [c["name"] for c in in_domain],
                key="jd_template",
                on_change=_apply_jd_template,
            )
        chosen = next((c for c in in_domain if c["name"] == st.session_state.get("jd_template")), None)
        if chosen and chosen.get("interview_role"):
            st.button(
                f"🎤 Practice a mock interview for {chosen['name']}",
                key="practice_for_role",
                on_click=go_to,
                args=("🎤 Mock Interview", chosen["interview_role"]),
            )
    jd_text = st.text_area(
        "Job description (optional)",
        height=150,
        key="jd_text_area",
        placeholder="Paste the job description you're targeting, or leave empty...",
        max_chars=20000,
    )

    if st.button("Analyze Resume", type="primary"):
        if not uploaded_file:
            st.warning("Please upload your resume (PDF, DOCX or TXT).")
        else:
            with st.spinner("Extracting text and analyzing..."):
                try:
                    out = services.analyze_and_save(
                        user["id"],
                        uploaded_file.getvalue(),
                        uploaded_file.name,
                        jd_text,
                        chosen["name"] if chosen else "",
                        "" if domain == "All domains" else domain,
                    )
                except ValueError as e:
                    st.error(str(e))
                    st.stop()
                except Exception as e:
                    st.error(f"Could not analyze this file: {e}")
                    st.stop()
            result = out["result"]
            # feed the mock interview: the job match when there is one, otherwise the resume's own skills
            st.session_state.resume_matched = list(result["matched_skills"] if result else out["resume_skills"])
            st.session_state.resume_missing = list(result["missing_skills"] if result else [])
            st.session_state.resume_analyzed = True
            st.session_state.resume_level = out["level"]
            st.session_state["resume_out"] = out

    out = st.session_state.get("resume_out")
    if out:
        rs, result = out["resume_score"], out["result"]
        st.success("Analysis complete! Your Mock Interview can now target your skills.")

        st.subheader(f"Your resume score: {rs['score']}/100 ({rs['grade']})")
        st.progress(min(int(rs["score"]), 100))
        st.write(rs["summary"])
        st.caption(
            "Checked on contact details, sections, skills, content quality, length and education. "
            "No job description is needed. Practice feedback, not how any employer's ATS scores a resume."
        )
        for c in rs["categories"]:
            with st.expander(f"{c['name']}: {c['score']}/{c['max']}", expanded=c["score"] < c["max"]):
                for k in c["checks"]:
                    icon = {"pass": "✅", "warn": "⚠️", "fail": "❌"}[k["status"]]
                    st.write(f"{icon} **{k['name']}** ({k['points']}/{k['max']}) — {k['why']}")
                    if k["fix"]:
                        st.caption("Fix: " + k["fix"])
        if rs["top_fixes"]:
            st.markdown("**🔧 Fix these first**")
            for i, f in enumerate(rs["top_fixes"], 1):
                st.write(f"{i}. {f}")

        hist = out.get("history") or {}
        st.markdown("#### 📈 Your progress")
        if hist.get("delta") is not None:
            sign = f"+{hist['delta']}" if hist["delta"] > 0 else str(hist["delta"])
            st.write(f"**{sign}** since your last analysis ({hist['previous_score']} → {rs['score']}).")
        else:
            st.caption("This is your first saved analysis. Fix the items above and analyze again to see your progress.")
        scores = [h["score"] for h in db.list_resume_analyses(user["id"])]
        if len(scores) >= 2:
            st.line_chart(pd.DataFrame({"Resume score": scores}))
        if hist.get("id"):
            from modules.pdf_report import generate_resume_pdf

            st.download_button(
                "📄 Download PDF report",
                data=generate_resume_pdf(out, uploaded_file.name if uploaded_file else ""),
                file_name="resume_report.pdf",
                mime="application/pdf",
                key="resume_pdf",
            )
        if out.get("bullet_tips"):
            st.markdown("#### ✍️ Bullet points to rewrite")
            st.caption("Patterns only. Use your own real numbers and facts: never write something you did not do.")
            for b in out["bullet_tips"]:
                st.write(f"**“{b['line']}”**")
                for issue in b["issues"]:
                    st.caption("• " + issue)
                st.caption("Pattern: " + b["example"])

        if result:
            st.subheader(f"🎯 Job match: {out['target']['label']} ({out['target']['source']})")
            if result.get("warning"):
                st.warning(result["warning"])
            m1, m2, m3 = st.columns(3)
            m1.metric("Overall Match Score", f"{result['final_score']}%")
            m2.metric("Skill Overlap", f"{result['skill_overlap_score']}%")
            m3.metric("Text Similarity (calibrated)", f"{result['text_match_score']}%")
            st.progress(min(int(result["final_score"]), 100))
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("#### ✅ Matched Skills")
                st.write(", ".join(result["matched_skills"]) or "None found — check skill phrasing matches common terms.")
                st.markdown("#### ⚠️ Missing Skills (in the job, not in your resume)")
                st.write(", ".join(result["missing_skills"]) or "None — great coverage!")
            with c2:
                st.markdown("#### ➕ Extra Skills (in your resume, not required here)")
                st.write(", ".join(result["extra_skills"]) or "—")
                if result.get("soft_skills_in_job"):
                    st.caption(
                        "The job also mentions "
                        + ", ".join(result["soft_skills_in_job"])
                        + ". Soft skills are not counted in the score: show them through your projects."
                    )
            if result["missing_skills"]:
                st.markdown("#### 📚 Learning resources for your missing skills")
                show_resources(result["missing_skills"][:8])
        else:
            st.info(
                "No target chosen, so only your resume score is shown. Pick a job domain, role or paste a job "
                "description above to also see a job match score."
            )

        st.subheader("💼 Roles that fit your resume")
        fits = [x for x in out["suggested_roles"] if x["match"] >= 20]
        if fits:
            for x in fits:
                extra = f" · to add: {', '.join(x['missing'][:4])}" if x["missing"] else ""
                st.write(f"**{x['role']}** ({x['domain']}): {x['match']}% of its skills{extra}")
        else:
            st.caption("No role matches 20% or more yet. Add more of your real skills to the resume to see suggestions.")

        profile = out["profile"]
        with st.expander("🎓 Education & background detected from your resume", expanded=False):
            e1, e2 = st.columns(2)
            e1.write("**Degrees / qualifications:** " + (", ".join(profile["degrees"]) or "—"))
            e1.write(
                f"**Experience level:** {out['level']} (because {out['level_reason']}; the mock interview starts with "
                f"{'harder' if out['level'] == 'experienced' else 'easier'} questions)"
            )
            e1.write("**CGPA:** " + (str(profile["cgpa"]) if profile["cgpa"] is not None else "—"))
            e2.write("**Institutions / companies:** " + (", ".join(profile["organizations"]) or "—"))
            e2.write("**Places:** " + (", ".join(profile["locations"]) or "—"))
        grouped = out["skills_by_category"]
        if grouped:
            st.markdown("#### 🗂️ Your Skills by Category")
            for cat, sk in grouped.items():
                st.write(f"**{cat}:** {', '.join(sk)}")
            chart_df = pd.DataFrame({"Category": list(grouped.keys()), "Skill Count": [len(v) for v in grouped.values()]}).set_index(
                "Category"
            )
            st.bar_chart(chart_df)

# ---------------------------------------------------------------------------
# MOCK INTERVIEW
# ---------------------------------------------------------------------------
elif page == "🎤 Mock Interview":
    st.title("🎤 AI Mock Interview")

    roles = all_roles()
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        role = st.selectbox("Target role", roles, key="mock_role")
    with col2:
        category = st.selectbox("Question type", ["all", "technical", "behavioral"])
    with col3:
        difficulty = st.selectbox("Difficulty", ["all", "easy", "medium", "hard"])
    with col4:
        num_q = st.slider("Number of questions", 2, 6, 3)

    use_resume = st.checkbox(
        "🎯 Target my resume analysis (prioritize questions on skills from my last Resume Analyzer run)",
        value=st.session_state.resume_analyzed,
        disabled=not st.session_state.resume_analyzed,
        help="Run the Resume Analyzer first to enable this.",
    )

    company_type = company_selector("company_standard")
    camera_setup_card("camera_consent_cb")

    if st.button("🔄 Start New Mock Interview", type="primary"):
        qs, n_targeted = build_interview_questions(role, category, num_q, difficulty, use_resume, company_type)
        if not qs:
            st.warning("No questions available for this combination. Try 'all' for type/difficulty.")
        else:
            st.session_state.interview_questions = qs
            st.session_state.interview_targeted = n_targeted if use_resume else 0
            st.session_state.interview_role = role
            st.session_state.interview_answers = {}
            st.session_state.interview_submitted = False
            st.session_state.attempt_id += 1
            st.session_state.interview_start_time = time.time()
            st.session_state.proctor_checked = False
            st.session_state.integrity_flags = {}
            st.session_state.integrity_done = {}
            st.session_state.integrity_result = None
            st.session_state.voice_consent = False

    if st.session_state.interview_questions:
        st.divider()
        attempt = st.session_state.attempt_id

        if st.session_state.interview_targeted:
            st.info(
                f"🎯 {st.session_state.interview_targeted} of {len(st.session_state.interview_questions)} "
                "questions were selected from your resume-vs-JD skills."
            )
        elif use_resume:
            st.caption("No question in the bank mentioned your resume skills for this role, so a general set was used.")

        # --- camera status (the camera is chosen on the setup screen above) ---
        if PROCTOR_AVAILABLE:
            if st.session_state.camera_consent:
                st.caption(
                    "📷 Camera checkpoints are ON: take a photo under each question. Photos are analysed in memory and never saved. "
                    "They give indicators for a reviewer, not proof of misconduct."
                )
            else:
                st.caption("📷 Camera is off. Tick the camera option above if you want eye-contact and integrity feedback.")

        # --- Time elapsed tracker ---
        if st.session_state.interview_start_time:
            elapsed = int(time.time() - st.session_state.interview_start_time)
            mins, secs = divmod(elapsed, 60)
            recommended_secs = len(st.session_state.interview_questions) * 180
            rec_mins = recommended_secs // 60
            tcol1, tcol2 = st.columns(2)
            tcol1.metric("⏱️ Time elapsed", f"{mins:02d}:{secs:02d}")
            tcol2.metric("🎯 Recommended budget", f"{rec_mins} min total")
            if elapsed > recommended_secs:
                st.caption(
                    "⏳ You're past the recommended time budget for this session — that's fine for practice, just be mindful of pacing in a real interview."
                )

        st.subheader(f"Role: {st.session_state.interview_role}")

        for i, q in enumerate(st.session_state.interview_questions):
            st.markdown(f"**Q{i + 1}. [{q['type'].title()} · {q.get('difficulty', 'medium').title()}] {q['question']}**")

            if PROCTOR_AVAILABLE and st.session_state.camera_consent:
                cp = st.camera_input(f"📷 Integrity checkpoint for Q{i + 1}", key=f"cp_{attempt}_{i}")
                if cp is not None:
                    cp_bytes = cp.getvalue()
                    cp_fp = hashlib.md5(cp_bytes).hexdigest()
                    if st.session_state.integrity_done.get(i, (None, None))[0] != cp_fp:
                        try:
                            res = analyze_frame(cp_bytes)
                            st.session_state.integrity_flags[i] = {
                                "flags": res["flags"],
                                "metrics": res.get("metrics"),
                                "t": time.time() - (st.session_state.interview_start_time or time.time()),
                            }
                            st.session_state.integrity_done[i] = (cp_fp, res)
                        except Exception as e:
                            st.session_state.integrity_done[i] = (
                                cp_fp,
                                {"severity": "warning", "message": f"Could not process photo: {e}"},
                            )
                            st.session_state.integrity_flags.pop(i, None)
                    shown = st.session_state.integrity_done[i][1]
                    (st.success if shown["severity"] == "ok" else st.warning if shown["severity"] in ("warning", "info") else st.error)(
                        shown["message"]
                    )

            text_key = f"ans_{attempt}_{q['id']}_{i}"
            audio_key = f"audio_{attempt}_{q['id']}_{i}"
            processed_key = f"processed_{audio_key}"

            with st.expander("🎙️ Record a voice answer instead (optional, offline — accuracy is moderate, review before submitting)"):
                st.caption(
                    "Your recording is transcribed immediately and never saved — only the "
                    "resulting text is kept, and only once you review and submit it below."
                )
                if not VOICE_AVAILABLE:
                    st.info(
                        "Voice answers are not available on this install because the optional speech packages are missing. "
                        "To enable them: stop the app, run  pip install -r requirements-voice.txt  in the same virtual "
                        "environment, then start the app again. Until then, please type your answer below."
                    )
                if VOICE_AVAILABLE:
                    secure_page_notice()
                if VOICE_AVAILABLE and not st.session_state.voice_consent:
                    st.session_state.voice_consent = st.checkbox(
                        "I consent to using my microphone for voice answers in this session",
                        key=f"voice_consent_cb_{attempt}_{i}",
                    )
                audio_file = st.audio_input("Record", key=audio_key) if (VOICE_AVAILABLE and st.session_state.voice_consent) else None
                if audio_file is not None:
                    audio_bytes = audio_file.getvalue()
                    fingerprint = hashlib.md5(audio_bytes).hexdigest()
                    if st.session_state.get(processed_key) != fingerprint:
                        with st.spinner("Transcribing offline and analysing delivery..."):
                            transcript, error = transcribe_audio(audio_bytes)
                            try:
                                st.session_state[f"speech_{text_key}"] = speech_analysis.analyze_audio(audio_bytes)
                            except ValueError:
                                st.session_state.pop(f"speech_{text_key}", None)
                        if transcript:
                            st.session_state[text_key] = transcript
                            st.success("Transcribed below — please review and correct any errors before submitting.")
                        else:
                            st.warning(error)
                        st.session_state[processed_key] = fingerprint
                    audio_metrics = st.session_state.get(f"speech_{text_key}")
                    if audio_metrics and not audio_metrics.get("silent"):
                        n_words = max(1, len((st.session_state.get(text_key) or "").split()))
                        rep_ = speech_analysis.communication_report(audio_metrics, n_words)
                        c1, c2, c3 = st.columns(3)
                        c1.metric("Pace", f"{rep_['wpm']} wpm", rep_["pace_label"])
                        c2.metric(
                            "Pauses", f"{audio_metrics['pause_count']}", f"longest {audio_metrics['longest_pause_s']}s", delta_color="off"
                        )
                        c3.metric("Communication", f"{rep_['communication_score']}%")

            answer = st.text_area(f"Your answer to Q{i + 1}", key=text_key, height=120, max_chars=6000)
            st.session_state.interview_answers[i] = answer
            st.divider()

        if st.session_state.interview_submitted and st.session_state.get("last_summary"):
            st.info("This interview is already submitted. Start a new one to try again.")
        elif st.button("✅ Submit All Answers for Evaluation", type="primary"):
            evaluations = []
            for i, q in enumerate(st.session_state.interview_questions):
                answer = st.session_state.interview_answers.get(i, "")
                speech = st.session_state.get(f"speech_ans_{attempt}_{q['id']}_{i}")
                if speech and speech.get("silent"):
                    speech = None
                evaluations.append(evaluate_answer(q, answer, speech=speech))

            summary = summarize_session(evaluations)
            cps = st.session_state.integrity_flags
            events = [{"type": f, "t": round(v["t"], 1)} for v in cps.values() for f in v["flags"]]
            elapsed_total = (time.time() - st.session_state.interview_start_time) if st.session_state.interview_start_time else 0
            summary["integrity"] = integrity_summary(
                events,
                frames_checked=len(cps),
                duration_s=elapsed_total,
                monitored=bool(st.session_state.camera_consent and PROCTOR_AVAILABLE and cps),
            )
            from modules.body_language import body_language_summary

            frames = [{"t": round(v["t"], 1), **(v.get("metrics") or {"frontal": None})} for v in cps.values()]
            if summary["integrity"].get("monitored"):
                summary["body_language"] = body_language_summary(frames)
            st.session_state.last_evaluations = evaluations
            st.session_state.last_summary = summary
            st.session_state.interview_submitted = True

            db.add_session(user["id"], st.session_state.interview_role, summary, evaluations)

        if st.session_state.interview_submitted:
            st.divider()
            st.subheader("📋 Results")

            summary = st.session_state.last_summary
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Overall Score", f"{summary['avg_overall_score']}%")
            s2.metric("Relevance", f"{summary['avg_relevance']}%")
            s3.metric("Confidence", f"{summary['avg_confidence']}%")
            s4.metric("Clarity", f"{summary['avg_clarity']}%")
            if "avg_communication" in summary:
                st.metric("🎙️ Communication (voice answers)", f"{summary['avg_communication']}%")

            for i, ev in enumerate(st.session_state.last_evaluations):
                with st.expander(f"Q{i + 1}: {ev['question']}  —  Score: {ev['overall_score']}%"):
                    c1, c2 = st.columns(2)
                    c1.write(f"**Relevance:** {ev['relevance_score']}%")
                    c1.write(f"**Keyword Coverage:** {ev['keyword_coverage']}%")
                    c2.write(f"**Confidence:** {ev['confidence_score']}%")
                    c2.write(f"**Clarity:** {ev['clarity_score']}%")
                    if "speech" in ev:
                        sp = ev["speech"]
                        st.write(
                            f"🎙️ **Communication:** {ev['communication_score']}% — {sp['wpm']} words/min "
                            f"({sp['pace_label']}), {sp['pause_count']} pause(s), longest {sp['longest_pause_s']}s"
                        )

                    if ev["matched_keywords"]:
                        st.write(f"✅ Covered concepts: {', '.join(ev['matched_keywords'])}")
                    if ev["missed_keywords"]:
                        st.write(f"❌ Missed concepts: {', '.join(ev['missed_keywords'])}")

                    st.markdown("**Feedback:**")
                    ins = ev.get("insights")
                    if ins:
                        tone = (
                            f" · Voice tone: {ev['speech']['tone_label']}"
                            if ev.get("speech", {}).get("tone_label", "not measured") != "not measured"
                            else ""
                        )
                        star = f" · STAR: {ins['star']['label']}" if ins.get("star") else ""
                        ml = (
                            f" · ML quality estimate: {ev['ml_quality']['label']} ({ev['ml_quality']['probability']}%)"
                            if ev.get("ml_quality")
                            else ""
                        )
                        st.caption(
                            f"🧠 Tone: {ins['sentiment']['label']} · Coherence: {ins['coherence']['label']}{star}"
                            + (f" · Fillers: {ins['fillers']['total']}" if ins["fillers"]["total"] else "")
                            + tone
                            + ml
                        )
                    for tip in shown_feedback(ev["feedback"]):
                        st.write(f"- {tip}")

                    with st.expander("💡 See a model answer for this question"):
                        q_obj = st.session_state.interview_questions[i]
                        st.write(q_obj["model_answer"])

            bl = summary.get("body_language")
            if bl:
                st.markdown("#### 🧍 Non-verbal communication")
                if bl.get("available"):
                    b1, b2, b3 = st.columns(3)
                    b1.metric("Non-verbal score", f"{bl['non_verbal_score']}/100")
                    b2.metric("Screen contact", f"{bl['eye_contact_pct']}%")
                    b3.metric("Posture", bl["posture_label"])
                    for tip in bl["tips"]:
                        st.write(f"- {tip}")
                    st.caption(bl["note"])
                else:
                    st.info(bl["message"])
            integ = summary.get("integrity")
            if integ:
                st.markdown("#### 🛡️ Integrity report")
                if not integ["monitored"]:
                    st.info(integ["message"] + " (Enable monitoring and take a checkpoint photo under each question.)")
                else:
                    i1, i2, i3 = st.columns(3)
                    i1.metric("Integrity score", f"{integ['score']}/100")
                    i2.metric("Risk", integ["risk"])
                    i3.metric("Checkpoints", integ["frames_checked"])
                    if integ["incident_count"] == 0:
                        st.success("No suspicious indicators were recorded.")
                    else:
                        for v in integ["counts"].values():
                            st.write(f"- {v['label']}: {v['incidents']}")
                    st.caption(integ["message"])

            topics = practice_topics(st.session_state.last_evaluations, st.session_state.resume_missing)
            if topics:
                st.markdown("#### 📚 Practice topics & learning resources")
                st.caption("Concepts you missed in this session, plus skills your resume analysis found missing.")
                show_resources(topics)

            st.success("Session saved to your Progress Dashboard.")

            pdf_bytes = generate_session_pdf(st.session_state.interview_role, summary, st.session_state.last_evaluations)
            st.download_button(
                "📄 Download this session as a PDF report",
                data=pdf_bytes,
                file_name=f"interviewai_pro_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
                mime="application/pdf",
            )

# ---------------------------------------------------------------------------
# APTITUDE ROUND
# ---------------------------------------------------------------------------
elif page == "🎯 Adaptive Interview":
    st.title("🎯 Adaptive Mock Interview")
    st.caption(
        "One question at a time. After every answer your level is re-estimated and the next question gets "
        "harder or easier (real-time adaptive learning). Learning pace: " + user_prefs()["pace"] + " (change it on the dashboard)."
    )
    ad = st.session_state.setdefault("adaptive", {"active": False, "answers": [], "step": None, "result": None, "last_eval": None})

    if not ad["active"] and not ad["result"]:
        c1, c2 = st.columns(2)
        with c1:
            ad_role = st.selectbox("Job role", all_roles(), key="ad_role")
        with c2:
            ad_total = st.slider("Number of questions", 2, 10, 5, key="ad_total")
        ad_company = company_selector("company_adaptive")
        camera_setup_card("ad_camera_consent")
        if VOICE_AVAILABLE:
            st.session_state.voice_consent = st.checkbox(
                "🎙️ Allow voice answers (offline transcription and delivery analysis)",
                value=st.session_state.voice_consent,
                key="ad_voice_consent",
            )
        if st.button("▶️ Start adaptive interview", type="primary"):
            try:
                step = services.adaptive_next(
                    user["id"],
                    ad_role,
                    [],
                    ad_total,
                    st.session_state.resume_level,
                    ad_company,
                    st.session_state.resume_matched,
                    st.session_state.resume_missing,
                )
                st.session_state.adaptive = {
                    "active": True,
                    "answers": [],
                    "step": step,
                    "result": None,
                    "last_eval": None,
                    "role": ad_role,
                    "total": ad_total,
                    "company": ad_company,
                    "shown_at": time.time(),
                    "started_at": time.time(),
                    "checkpoints": {},
                    "speech": {},
                }
                st.rerun()
            except LookupError:
                st.warning("No questions are available for this role.")
    elif ad["active"]:
        step = ad["step"]
        q = step["next_question"]
        idx = len(ad["answers"])
        m1, m2, m3 = st.columns(3)
        m1.metric("Question", f"{idx + 1} / {ad['total']}")
        m2.metric("Your level", step["level"])
        m3.metric("This question", q["difficulty"])
        st.caption("🔁 " + step["reason"])
        if ad["last_eval"]:
            msg = f"Previous answer: {ad['last_eval']['overall_score']}%. " + (
                ad["last_eval"]["feedback"][0] if ad["last_eval"]["feedback"] else ""
            )
            (st.success if ad["last_eval"]["overall_score"] >= 70 else st.warning)(msg)
        st.markdown(f"**[{q['type']} · {q['difficulty']}] {q['question']}**")
        text_key = f"ad_ans_{id(ad)}_{idx}"
        if PROCTOR_AVAILABLE and st.session_state.camera_consent:
            cp = st.camera_input(f"📷 Integrity checkpoint for Q{idx + 1}", key=f"ad_cp_{id(ad)}_{idx}")
            if cp is not None:
                try:
                    res = analyze_frame(cp.getvalue())
                    ad["checkpoints"][idx] = {"flags": res["flags"], "metrics": res.get("metrics"), "t": time.time() - ad["started_at"]}
                    (st.success if res["severity"] == "ok" else st.warning)(res["message"])
                except Exception as e:
                    st.warning(f"Could not process the photo: {e}")
        if VOICE_AVAILABLE and st.session_state.voice_consent:
            audio_file = st.audio_input("Record your answer", key=f"ad_audio_{id(ad)}_{idx}")
            if audio_file is not None:
                audio_bytes = audio_file.getvalue()
                fp = hashlib.md5(audio_bytes).hexdigest()
                if ad.get("audio_fp") != (idx, fp):
                    with st.spinner("Transcribing offline and analysing delivery..."):
                        transcript, error = transcribe_audio(audio_bytes)
                        try:
                            ad["speech"][idx] = speech_analysis.analyze_audio(audio_bytes)
                        except ValueError:
                            ad["speech"].pop(idx, None)
                    if transcript:
                        st.session_state[text_key] = transcript
                        st.success("Transcribed below: please review and correct any errors before submitting.")
                    else:
                        st.warning(error)
                    ad["audio_fp"] = (idx, fp)
        ans = st.text_area("Your answer", key=text_key, height=140, max_chars=6000)
        last = idx + 1 == ad["total"]
        if st.button("✅ Submit last answer" if last else "➡️ Submit and get next question", type="primary"):
            used = round(time.time() - ad["shown_at"], 1)
            sp = ad["speech"].get(idx)
            entry = {"id": q["id"], "answer": ans, "time_s": used, "speech": sp if sp and not sp.get("silent") else None}
            answers = ad["answers"] + [entry]
            step2 = services.adaptive_next(
                user["id"],
                ad["role"],
                answers,
                ad["total"],
                st.session_state.resume_level,
                ad["company"],
                st.session_state.resume_matched,
                st.session_state.resume_missing,
            )
            ad["answers"], ad["step"], ad["last_eval"] = answers, step2, step2["evaluations"][-1]
            if step2["finished"]:
                cps = ad["checkpoints"]
                integrity = None
                if st.session_state.camera_consent and PROCTOR_AVAILABLE:
                    integrity = {
                        "monitored": bool(cps),
                        "frames_checked": len(cps),
                        "duration_s": time.time() - ad["started_at"],
                        "events": [{"type": f, "t": round(v["t"], 1)} for v in cps.values() for f in v["flags"]],
                        "frames": [{"t": round(v["t"], 1), **(v.get("metrics") or {"frontal": None})} for v in cps.values()],
                    }
                ad["result"] = services.evaluate_submission(user["id"], ad["role"], answers, st.session_state.resume_missing, integrity)
                ad["active"] = False
            else:
                ad["shown_at"] = time.time()
            st.rerun()
    else:
        res, step = ad["result"], ad["step"]
        st.subheader("Results")
        r1, r2 = st.columns(2)
        r1.metric("Overall", f"{res['summary']['avg_overall_score']}%")
        r2.metric("Final level", step["level"])
        st.markdown("#### How the difficulty adapted")
        for i, t in enumerate(step["trail"], start=1):
            st.write(f"Q{i}: {t['difficulty']} → scored {t['score']}% → ability {t['theta_after']}")
        for i, ev in enumerate(res["evaluations"], start=1):
            with st.expander(f"Q{i}. {ev['question']} — {ev['overall_score']}%"):
                ins = ev.get("insights")
                if ins:
                    star = f" · STAR: {ins['star']['label']}" if ins.get("star") else ""
                    ml = (
                        f" · ML quality estimate: {ev['ml_quality']['label']} ({ev['ml_quality']['probability']}%)"
                        if ev.get("ml_quality")
                        else ""
                    )
                    st.caption(f"🧠 Tone: {ins['sentiment']['label']} · Coherence: {ins['coherence']['label']}{star}{ml}")
                for tip in shown_feedback(ev["feedback"]):
                    st.write(f"- {tip}")
        bl = res["summary"].get("body_language")
        if bl:
            st.markdown("#### 🧍 Non-verbal communication")
            if bl.get("available"):
                for tip in bl["tips"]:
                    st.write(f"- {tip}")
                st.caption(bl["note"])
            else:
                st.info(bl["message"])
        st.success("Session saved to your Progress Dashboard.")
        if st.button("🔄 New adaptive interview"):
            st.session_state.adaptive = {"active": False, "answers": [], "step": None, "result": None, "last_eval": None}
            st.rerun()

elif page == "🧮 Aptitude Round":
    st.title("🧮 Aptitude Round")
    st.write("Practice the aptitude section that most campus placement drives include. Answers are graded instantly with explanations.")

    c1, c2 = st.columns(2)
    with c1:
        apt_cat = st.selectbox(
            "Section",
            ["all"] + aptitude.get_categories(),
            format_func=lambda x: "All sections" if x == "all" else aptitude.CATEGORY_LABELS[x],
        )
    with c2:
        apt_n = st.slider("Number of questions", 5, 15, 10)

    if st.button("▶️ Start Aptitude Test", type="primary"):
        st.session_state.apt_questions = aptitude.get_aptitude_questions(apt_cat, apt_n)
        st.session_state.apt_attempt += 1
        st.session_state.apt_result = None
        st.session_state.apt_category = apt_cat

    if st.session_state.apt_questions:
        st.divider()
        attempt = st.session_state.apt_attempt
        result = st.session_state.apt_result

        if result is None:
            for i, q in enumerate(st.session_state.apt_questions):
                st.markdown(f"**Q{i + 1}. [{aptitude.CATEGORY_LABELS[q['category']]}]** {q['question']}")
                st.radio("Choose one", q["options"], index=None, key=f"apt_{attempt}_{q['id']}", label_visibility="collapsed")
            if st.button("✅ Submit Test", type="primary"):
                chosen = {}
                for q in st.session_state.apt_questions:
                    pick = st.session_state.get(f"apt_{attempt}_{q['id']}")
                    chosen[q["id"]] = q["options"].index(pick) if pick in q["options"] else None
                res = aptitude.grade(st.session_state.apt_questions, chosen)
                db.add_aptitude_result(
                    user["id"],
                    st.session_state.get("apt_category", "all"),
                    res["score"],
                    res["total"],
                    res["details"],
                )
                st.session_state.apt_result = res
                st.rerun()
        else:
            st.subheader("📋 Aptitude Results")
            m1, m2 = st.columns(2)
            m1.metric("Score", f"{result['score']} / {result['total']}")
            m2.metric("Percentage", f"{result['percent']}%")
            for cat, v in result["by_category"].items():
                st.write(f"**{aptitude.CATEGORY_LABELS[cat]}:** {v['score']} / {v['total']}")
            st.divider()
            for i, d in enumerate(result["details"]):
                icon = "✅" if d["correct"] else "❌"
                with st.expander(f"{icon} Q{i + 1}: {d['question']}"):
                    your = d["options"][d["your_answer"]] if d["your_answer"] is not None else "Not answered"
                    st.write(f"**Your answer:** {your}")
                    st.write(f"**Correct answer:** {d['options'][d['correct_answer']]}")
                    st.write(f"**Explanation:** {d['explanation']}")
            st.success("Result saved to your Progress Dashboard.")

# ---------------------------------------------------------------------------
# CODING ROUND
# ---------------------------------------------------------------------------
elif page == "💻 Coding Round":
    st.title("💻 Coding Round")
    st.write(
        "Solve Python problems and get graded against test cases. "
        "Use **Run tests** to practise, **Submit & save score** to record your result on the dashboard."
    )

    if not coding.execution_enabled():
        st.warning("Code execution is disabled on this deployment (CODE_EXEC=off). Run the app locally to use the coding round.")
        st.stop()

    problems = coding.get_problems()
    chosen = st.selectbox("Choose a problem", problems, format_func=lambda p: f"{p['id']} · {p['title']} ({p['difficulty']})")
    st.markdown(f"**{chosen['title']}** — {chosen['statement']}")
    st.caption(
        "Allowed: plain Python and the standard library's math/string/collection tools. "
        "Imports such as os, sys, subprocess, socket and calls such as eval, exec, open are blocked. "
        f"Time limit: {coding.TIMEOUT_SECONDS} seconds."
    )

    code = st.text_area("Your solution", value=chosen["starter"], height=260, key=f"code_{chosen['id']}", max_chars=20000)

    b1, b2 = st.columns(2)
    run_clicked = b1.button("▶️ Run tests")
    submit_clicked = b2.button("✅ Submit & save score", type="primary")

    if run_clicked or submit_clicked:
        with st.spinner("Running your code..."):
            outcome = coding.run_submission(chosen, code)
        st.session_state.code_results[chosen["id"]] = outcome
        if submit_clicked and outcome["ok"]:
            db.add_aptitude_result(
                user["id"], "coding", outcome["passed"], outcome["total"], [{"problem": chosen["id"], "title": chosen["title"]}]
            )
            st.toast("Score saved to your dashboard.")

    outcome = st.session_state.code_results.get(chosen["id"])
    if outcome:
        if not outcome["ok"]:
            st.error(outcome["error"])
        else:
            m1, m2 = st.columns(2)
            m1.metric("Test cases passed", f"{outcome['passed']} / {outcome['total']}")
            m2.metric("Score", f"{outcome['percent']}%")
            if outcome["passed"] == outcome["total"]:
                st.success("All test cases passed!")
            rows = [
                {
                    "Input": ", ".join(repr(a) for a in c["args"]),
                    "Expected": repr(c["expected"]),
                    "Your output": c["got"],
                    "Result": "✅ Pass" if c["ok"] else "❌ Fail",
                }
                for c in outcome["cases"]
            ]
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# PROGRESS DASHBOARD
# ---------------------------------------------------------------------------
elif page == "📊 Progress Dashboard":
    st.title("📊 Progress Dashboard")

    history = db.get_sessions(user["id"])
    apt_history = db.get_aptitude_results(user["id"])

    from modules import readiness as _readiness

    ready = _readiness.compute(user["id"])
    st.subheader(f"🎯 Placement readiness: {ready['score']}/100 ({ready['level']})")
    st.progress(min(int(ready["score"]), 100))
    cols = st.columns(len(ready["components"]))
    for col, comp in zip(cols, ready["components"]):
        col.metric(comp["name"], "not tried" if comp["value"] is None else f"{round(comp['value'])}%")
    for tip in ready["next_actions"]:
        st.caption("Do next: " + tip)
    st.caption("Built only from what you have done. Parts you have not tried are left out, not counted as zero.")

    lp = services.learning_path_for_user(user["id"])
    with st.container(border=True):
        st.markdown("#### 🧭 Your learning path")
        if lp["has_data"]:
            l1, l2, l3, l4 = st.columns(4)
            l1.metric("Level", lp["level"])
            l2.metric("Trend", lp["trend"])
            l3.metric("Next difficulty", lp["recommended_difficulty"])
            l4.metric("Weakest area", lp["weakest_dimension"])
            for s_ in lp["next_steps"]:
                st.write(f"- {s_}")
        else:
            st.caption(lp["message"])
    with st.expander("⚙️ Practice preferences (feedback detail, learning pace, time limit)"):
        cur = user_prefs()
        p1, p2, p3 = st.columns(3)
        fd = p1.selectbox(
            "Feedback detail", ["detailed", "concise"], index=["detailed", "concise"].index(cur["feedback_detail"]), key="pref_fd"
        )
        pace = p2.selectbox(
            "Learning pace", ["gentle", "standard", "fast"], index=["gentle", "standard", "fast"].index(cur["pace"]), key="pref_pace"
        )
        secs = p3.number_input("Pressure mode time limit (seconds)", 30, 600, int(cur["pressure_seconds"]), key="pref_secs")
        if st.button("Save preferences"):
            err = services.save_preferences(user["id"], fd, pace, secs)
            st.error(err) if err else st.success("Preferences saved.")

    tab_int, tab_apt, tab_data = st.tabs(["🎤 Interviews", "🧮 Aptitude & Coding", "🔒 My data"])

    with tab_int:
        if not history:
            st.info("No mock interview sessions yet. Complete one under 'Mock Interview' to see your progress here.")
        else:
            rows = []
            for n, session in enumerate(history, start=1):
                rows.append(
                    {
                        "Session": f"#{n}",
                        "Date": session["timestamp"],
                        "Role": session["role"],
                        "Overall Score": session["summary"]["avg_overall_score"],
                        "Relevance": session["summary"]["avg_relevance"],
                        "Keyword Coverage": session["summary"]["avg_keyword_coverage"],
                        "Confidence": session["summary"]["avg_confidence"],
                        "Clarity": session["summary"]["avg_clarity"],
                    }
                )
            df = pd.DataFrame(rows)

            st.markdown("#### Score Trend Across Sessions")
            st.line_chart(df.set_index("Session")[["Overall Score", "Relevance", "Confidence", "Clarity"]])

            st.markdown("#### Session History")
            st.dataframe(df, width="stretch")
            st.download_button(
                "⬇️ Download session history as CSV",
                data=df.to_csv(index=False).encode("utf-8"),
                file_name="interviewai_pro_session_history.csv",
                mime="text/csv",
            )

            st.download_button(
                "📄 Download full progress report (PDF with graphs)",
                data=generate_progress_pdf(user["username"], history, apt_history),
                file_name="interviewai_pro_progress_report.pdf",
                mime="application/pdf",
            )

            st.markdown("#### Strengths & weaknesses across ALL sessions")
            dims = {
                "Relevance": df["Relevance"].mean(),
                "Keyword Coverage": df["Keyword Coverage"].mean(),
                "Confidence": df["Confidence"].mean(),
                "Clarity": df["Clarity"].mean(),
            }
            best = max(dims, key=dims.get)
            worst = min(dims, key=dims.get)
            d1, d2 = st.columns(2)
            d1.success(f"💪 Strongest area: {best} (avg {dims[best]:.1f}%)")
            d2.error(f"🎯 Needs most work: {worst} (avg {dims[worst]:.1f}%)")
            st.bar_chart(pd.Series(dims, name="Average score (%)"))

            missed = aggregate_missed(history)
            if missed:
                st.markdown("#### 🔁 Concepts you keep missing")
                show_resources([m[0] for m in missed[:6]])

            latest = history[-1]["summary"]
            st.markdown("#### Latest Session Highlights")
            c1, c2 = st.columns(2)
            c1.success(f"💪 Strongest: {latest['strongest_question']} ({latest['strongest_score']}%)")
            c2.error(f"🎯 Needs work: {latest['weakest_question']} ({latest['weakest_score']}%)")

    with tab_apt:
        if not apt_history:
            st.info("No aptitude or coding results yet. Try the 'Aptitude Round' or 'Coding Round' pages.")
        else:
            adf = pd.DataFrame(
                [
                    {
                        "Attempt": f"#{n}",
                        "Date": a["timestamp"],
                        "Section": {**aptitude.CATEGORY_LABELS, "coding": "Coding Assessment"}.get(a["category"], "All sections"),
                        "Score": f"{a['score']}/{a['total']}",
                        "Percent": a["percent"],
                    }
                    for n, a in enumerate(apt_history, start=1)
                ]
            )
            st.line_chart(adf.set_index("Attempt")[["Percent"]])
            st.dataframe(adf, width="stretch")

    with tab_data:
        st.write("Your interview and aptitude history is stored in the database and visible only to your account.")
        with st.expander("🔑 Change my password"):
            with st.form("change_password_form", clear_on_submit=True):
                old_pw = st.text_input("Current password", type="password")
                new_pw = st.text_input("New password (min 8 characters, letters + numbers)", type="password", max_chars=128)
                if st.form_submit_button("Change password"):
                    err = auth.change_password(user["username"], old_pw, new_pw)
                    st.error(err) if err else st.success("Password changed.")
        with st.expander("🔑 Recovery code"):
            st.caption("Lets you reset a forgotten password without e-mail. A new code cancels the old one.")
            with st.form("recovery_form", clear_on_submit=True):
                rc_pw = st.text_input("Your password", type="password", max_chars=128)
                if st.form_submit_button("Show a new recovery code"):
                    row = db.get_user(user["username"])
                    if row and auth.verify_password(rc_pw, row["password_hash"]):
                        st.success("Your new recovery code (shown once):")
                        st.code(auth.issue_recovery_code(row["id"]))
                    else:
                        st.error("Password is incorrect.")
        with st.expander("🗑️ Delete my history"):
            confirm_hist = st.checkbox(
                "I understand this permanently deletes all my interview and aptitude history.", key="confirm_delete_history"
            )
            if st.button("Delete my history", disabled=not confirm_hist):
                db.delete_sessions(user["id"])
                db.delete_aptitude_results(user["id"])
                db.delete_resume_analyses(user["id"])
                db.delete_revision(user["id"])
                db.delete_simulations(user["id"])
                st.success("History deleted.")
                st.rerun()
        with st.expander("⚠️ Delete my account"):
            admins_left = db.count_admins() - (1 if is_admin else 0)
            if is_admin and admins_left < 1:
                st.warning("You are the only administrator. Promote another user in the Admin Panel first.")
            else:
                confirm_acc = st.checkbox("I understand this permanently deletes my account and all my data.", key="confirm_delete_account")
                if st.button("Delete my account", disabled=not confirm_acc):
                    db.delete_user(user["id"])
                    db.add_audit(user["username"], "account.delete", user["username"])
                    for k in list(st.session_state.keys()):
                        del st.session_state[k]
                    st.rerun()

# ---------------------------------------------------------------------------
# ADMIN PANEL
# ---------------------------------------------------------------------------
elif page == "🛠️ Admin Panel" and is_admin:
    st.title("🛠️ Admin Panel")
    t_stats, t_q, t_users, t_cat = st.tabs(["📈 System stats", "❓ Questions", "👥 Users", "🗂️ Job categories"])

    with t_stats:
        s = db.get_stats()
        a1, a2, a3, a4, a5 = st.columns(5)
        a1.metric("Registered users", s["users"])
        a2.metric("Interview sessions", s["sessions"])
        a3.metric("Aptitude attempts", s["aptitude_attempts"])
        a4.metric("Coding submissions", s["coding_attempts"])
        a5.metric("Custom questions", s["custom_questions"])
        b1, b2, b3 = st.columns(3)
        b1.metric("Avg interview score", f"{s['avg_interview_score']}%")
        b2.metric("Avg aptitude score", f"{s['avg_aptitude_percent']}%")
        b3.metric("Database", s["database"] + (f" ({s['db_size_kb']} KB)" if s["db_size_kb"] is not None else ""))
        if s["sessions_per_day"]:
            st.markdown("#### Interview sessions per day")
            st.bar_chart(pd.Series(s["sessions_per_day"], name="Sessions"))
        if s["sessions_per_role"]:
            st.markdown("#### Sessions by role")
            st.bar_chart(pd.Series(s["sessions_per_role"], name="Sessions"))

    with t_q:
        st.markdown("#### Add a custom interview question")
        with st.form("add_question_form", clear_on_submit=True):
            q_role = st.text_input("Role (existing role name, or a new one)", max_chars=80)
            f1, f2 = st.columns(2)
            q_type = f1.selectbox("Type", ["technical", "behavioral"])
            q_diff = f2.selectbox("Difficulty", ["easy", "medium", "hard"], index=1)
            q_text = st.text_area("Question", max_chars=2000)
            q_model = st.text_area("Model answer (used for the 'relevance' score and shown to candidates)", max_chars=6000)
            q_kw = st.text_input("Keywords / concepts a good answer should mention (comma-separated)", max_chars=1000)
            if st.form_submit_button("Add question", type="primary"):
                if not (q_role.strip() and q_text.strip() and q_model.strip() and q_kw.strip()):
                    st.error("Role, question, model answer and at least one keyword are required.")
                else:
                    db.add_question(q_role, q_type, q_diff, q_text, q_model, q_kw.split(","), created_by=user["id"])
                    db.add_audit(user["username"], "question.add", q_role)
                    st.success("Question added. It will appear in new mock interviews for that role.")
                    st.rerun()

        st.markdown("#### Existing custom questions")
        cq = db.list_questions()
        if not cq:
            st.info("No custom questions yet. The built-in question bank is always available.")
        for q in cq:
            with st.expander(f"#{q['id']} · {q['role']} · {q['type']} · {q['difficulty']} — {q['question'][:70]}"):
                with st.form(f"edit_q_{q['id']}"):
                    e_role = st.text_input("Role", value=q["role"], max_chars=80)
                    e1, e2 = st.columns(2)
                    e_type = e1.selectbox("Type", ["technical", "behavioral"], index=["technical", "behavioral"].index(q["type"]))
                    e_diff = e2.selectbox("Difficulty", ["easy", "medium", "hard"], index=["easy", "medium", "hard"].index(q["difficulty"]))
                    e_text = st.text_area("Question", value=q["question"], max_chars=2000)
                    e_model = st.text_area("Model answer", value=q["model_answer"], max_chars=6000)
                    e_kw = st.text_input("Keywords (comma-separated)", value=", ".join(q["keywords"]), max_chars=1000)
                    if st.form_submit_button("Save changes"):
                        if e_role.strip() and e_text.strip() and e_model.strip() and e_kw.strip():
                            db.update_question(q["id"], e_role, e_type, e_diff, e_text, e_model, e_kw.split(","))
                            db.add_audit(user["username"], "question.update", q["id"])
                            st.rerun()
                        else:
                            st.error("All fields are required.")
                b1, b2 = st.columns(2)
                label = "Deactivate" if q["active"] else "Activate"
                if b1.button(label, key=f"toggle_q_{q['id']}"):
                    db.set_question_active(q["id"], not q["active"])
                    db.add_audit(user["username"], "question.toggle", q["id"])
                    st.rerun()
                if b2.button("Delete", key=f"del_q_{q['id']}"):
                    db.delete_question(q["id"])
                    db.add_audit(user["username"], "question.delete", q["id"])
                    st.rerun()

    with t_users:
        urows = db.list_users()
        st.dataframe(pd.DataFrame(urows), width="stretch")
        st.caption("Passwords are hashed and never visible, even to admins.")
        others = [u for u in urows if u["id"] != user["id"]]
        if not others:
            st.info("No other users yet.")
        else:
            target = st.selectbox("Select a user", others, format_func=lambda u: f"{u['username']} ({u['role']})")
            u1, u2 = st.columns(2)
            if target["role"] == "user":
                if u1.button("Promote to admin"):
                    db.set_user_role(target["id"], "admin")
                    db.add_audit(user["username"], "user.role_change", f"{target['username']} -> admin")
                    st.rerun()
            else:
                if u1.button("Demote to user"):
                    db.set_user_role(target["id"], "user")
                    db.add_audit(user["username"], "user.role_change", f"{target['username']} -> user")
                    st.rerun()
            confirm_u = u2.checkbox("Confirm delete (removes the user and all their data)", key="confirm_del_user")
            if u2.button("Delete user", disabled=not confirm_u):
                db.delete_user(target["id"])
                db.add_audit(user["username"], "user.delete", target["username"])
                st.rerun()

    with t_cat:
        st.write("Job categories appear as templates in the Resume Analyzer (they pre-fill the job description box).")
        with st.form("add_category_form", clear_on_submit=True):
            c_name = st.text_input("Category name (e.g. Backend Developer)", max_chars=80)
            c_jd = st.text_area("Default job description text", max_chars=20000)
            if st.form_submit_button("Add category", type="primary"):
                if not c_name.strip() or not c_jd.strip():
                    st.error("Name and job description are both required.")
                elif db.add_category(c_name, c_jd):
                    db.add_audit(user["username"], "category.add", c_name.strip())
                    st.success("Category added.")
                    st.rerun()
                else:
                    st.error("A category with that name already exists.")
        for c in db.list_categories():
            with st.expander(c["name"]):
                st.write(c["jd_text"])
                if st.button("Delete category", key=f"del_cat_{c['id']}"):
                    db.delete_category(c["id"])
                    db.add_audit(user["username"], "category.delete", c["name"])
                    st.rerun()
