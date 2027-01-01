"""
Integration tests against the REAL application (no stubs).

  1. Import audit      every import in app.py and modules/*.py resolves, and every name
                       imported from modules.* really exists (this is the check that would
                       have caught a missing module)
  2. Data audit        data files exist and have the structure the code expects
  3. App flows         the real Streamlit script is run with Streamlit's AppTest: register,
                       login, resume upload (real PDF), job-category template, resume-targeted
                       mock interview, aptitude, coding, dashboard, admin, data isolation
  4. Server boot       `streamlit run frontend/streamlit/app.py` really starts and reports healthy

Run from the project root:   python backend/tests/test_integration.py
"""

import ast
import importlib
import importlib.util
import io
import json
import os

os.environ["REQUIRE_EMAIL"] = "off"  # these flows register without email
os.environ.setdefault("RATE_LIMIT", "off")  # tests make many calls from one address
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the backend folder
APP = os.path.join(os.path.dirname(ROOT), "frontend", "streamlit", "app.py")  # the Streamlit app
os.chdir(ROOT)
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or ("sqlite:///" + os.path.join(TMP, "integration.db"))
if os.environ.get("TEST_DATABASE_URL"):
    from modules import db as _db

    _db.metadata.drop_all(_db.engine)  # clean slate on the dedicated TEST database

PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


# ------------------------------------------------------------------ 1. import audit
def audit_file(path):
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    # imports inside try/except are OPTIONAL packages (spaCy, voice, ...): the app handles their absence
    optional = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            for stmt in node.body:
                optional.update(id(n) for n in ast.walk(stmt))
    for node in ast.walk(tree):
        if id(node) in optional:
            continue
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            top = node.module.split(".")[0]
            check(importlib.util.find_spec(top) is not None, f"{path}: '{top}' is installed/importable")
            if top == "modules":
                mod = importlib.import_module(node.module)
                for alias in node.names:
                    check(
                        hasattr(mod, alias.name) or importlib.util.find_spec(f"{node.module}.{alias.name}"),
                        f"{path}: {node.module}.{alias.name} exists",
                    )
        elif isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                check(importlib.util.find_spec(top) is not None, f"{path}: '{top}' is installed/importable")


files = [APP, os.path.join("api", "main.py")] + [os.path.join("modules", f) for f in sorted(os.listdir("modules")) if f.endswith(".py")]
for f in files:
    audit_file(f)
for required in [
    "resume_parser",
    "matcher",
    "interview_engine",
    "proctor",
    "voice_input",
    "pdf_report",
    "db",
    "auth",
    "aptitude",
    "coding",
    "resume_link",
    "resources",
    "resume_entities",
    "speech_analysis",
    "semantic",
    "services",
]:
    check(os.path.exists(os.path.join("modules", required + ".py")), f"modules/{required}.py present")
print(f"1. import audit OK ({len(files)} files)")

# ------------------------------------------------------------------ 2. data audit
for f in [
    "question_bank.json",
    "skill_taxonomy.json",
    "aptitude_bank.json",
    "learning_resources.json",
    "haarcascade_frontalface_default.xml",
]:
    check(os.path.exists(os.path.join("data", f)), f"data/{f} present")
bank = json.load(open("data/question_bank.json"))
check(len(bank) == 101 and len({q["id"] for q in bank}) == 101, "question bank: 101 unique questions")
check(all(q["keywords"] and q["model_answer"] and q["role"] and q["skills"] for q in bank), "every question complete + skill-tagged")
_tax = json.load(open("data/skill_taxonomy.json"))["categories"]
_all = {x for v in _tax.values() for x in v}
check(all(set(q["skills"]) <= _all for q in bank), "every question skill tag exists in the taxonomy")
check(len(json.load(open("data/aptitude_bank.json"))) == 60, "aptitude bank: 60 questions")
print("2. data audit OK")

# ------------------------------------------------------------------ 3. app flows (real modules)
from streamlit.testing.v1 import AppTest
from modules import services
from reportlab.pdfgen import canvas

pdf_buf = io.BytesIO()
c = canvas.Canvas(pdf_buf)
y = 780
for line in [
    "Uma N | Kavali, Andhra Pradesh",
    "B.Tech in Computer Science, Visvodaya Institute of Technology, 2023-2027, CGPA: 7.75",
    "Skills: Python, pandas, NLP, scikit-learn, Git",
    "Projects: Fake Job Detection using NLP and Python; InterviewAI Pro with Streamlit",
]:
    c.drawString(60, y, line)
    y -= 20
c.save()
RESUME_PDF = os.path.join(TMP, "resume.pdf")
open(RESUME_PDF, "wb").write(pdf_buf.getvalue())

WRAPPER = f"""
import io, streamlit as st
class _F(io.BytesIO):
    name = "resume.pdf"
st.file_uploader = lambda *a, **k: _F(open({RESUME_PDF!r}, "rb").read())
exec(open({APP!r}, encoding="utf-8").read())
"""


def txt(at, label):
    return [t for t in at.text_input if t.label.startswith(label)][0]


def click(at, label):
    [b for b in at.button if label in b.label][0].click()
    at.run()
    check(not at.exception, f"no exception after clicking '{label}': {[e.value for e in at.exception]}")


def fresh():
    at = AppTest.from_file(APP, default_timeout=90).run()
    check(not at.exception, f"app starts without exceptions: {[e.value for e in at.exception]}")
    return at


def nav(at, page):
    at.sidebar.radio[0].set_value(page)
    at.run()
    check(not at.exception, f"page '{page}' renders: {[e.value for e in at.exception]}")


# 3.1 auth
at = fresh()
check(any("Login" in t.label for t in at.tabs), "auth gate is shown first")
txt(at, "Choose a username").set_value("admin_uma")
txt(at, "Password (min").set_value("Secret123")
txt(at, "Confirm password").set_value("Secret123")
click(at, "Create account")
check(at.session_state.user["role"] == "admin", "first registered user is admin")
check(
    bool(at.session_state.pending_recovery) and len(at.session_state.pending_recovery) == 14,
    "a recovery code is shown right after registering",
)
check(any("Save your recovery code" in t.value for t in at.title), "recovery code screen is shown")
check([b for b in at.button if "Continue to the app" in b.label][0].disabled, "continue is disabled until the box is ticked")
at.checkbox[0].check()
at.run()
click(at, "Continue to the app")
check(not at.session_state.pending_recovery and at.sidebar.radio, "after confirming, the app opens")

b = fresh()
txt(b, "Choose a username").set_value("bob")
txt(b, "Password (min").set_value("weak")
txt(b, "Confirm password").set_value("weak")
click(b, "Create account")
check(b.session_state.user is None and b.error, "weak password rejected")
txt(b, "Password (min").set_value("Goodpass1")
txt(b, "Confirm password").set_value("Goodpass1")
click(b, "Create account")
check(b.session_state.user["role"] == "user", "second user is a normal user")
b.checkbox[0].check()
b.run()
click(b, "Continue to the app")
check(not any("Admin" in o for o in b.sidebar.radio[0].options), "normal user cannot see Admin Panel")

# 3.2 resume analyzer with a REAL pdf (separate session using the upload wrapper)
r = AppTest.from_string(WRAPPER, default_timeout=90)
r.session_state["user"] = {"id": 2, "username": "bob", "email": "", "role": "user"}
r.run()
check(not r.exception, "wrapper app starts")
nav(r, "📄 Resume Analyzer")
sb = [s for s in r.selectbox if "Job category template" in s.label][0]
sb.set_value("ML Engineer")
r.run()
jd = [t for t in r.text_area if t.label.startswith("Job description")][0]
check("scikit-learn" in jd.value, "job category template fills the JD box")
click(r, "Analyze Resume")
check(r.session_state.resume_analyzed, "resume analysis completed")
matched, missing = r.session_state.resume_matched, r.session_state.resume_missing
check({"python", "pandas", "nlp", "scikit-learn"} <= set(matched), f"real PDF skills matched: {matched}")
check("deep learning" in missing or "numpy" in missing, f"missing skills identified: {missing}")
check(not set(matched) & set(missing), "matched and missing are disjoint")
check(any("Your resume score:" in s.value for s in r.subheader), "resume score shown in Streamlit")
check(any("Job match:" in s.value for s in r.subheader), "job match shown in Streamlit")
panel = [e for e in r.expander if "Education & background" in e.label][0]
panel_text = " ".join(m.value for m in panel.markdown)
check("B.Tech" in panel_text and "7.75" in panel_text, "education panel shows degree + CGPA")
check(any("Learning resources" in m.value for m in r.markdown), "learning resources shown for missing skills")

# 3.3 resume-targeted interview, answered with model answers, then evaluated
nav(r, "🎤 Mock Interview")
role_box = [s for s in r.selectbox if s.label == "Target role"][0]
role_box.set_value("ML Engineer")
r.run()
cb = [c for c in r.checkbox if "Target my resume" in c.label][0]
check(not cb.proto.disabled and cb.value, "resume-target option enabled after analysis")
click(r, "Start New Mock")
qs = r.session_state.interview_questions
check(
    len(qs) == 3 and r.session_state.interview_targeted >= 1,
    f"interview built, {r.session_state.interview_targeted}/3 targeted at resume skills",
)
for ta in r.text_area:
    if ta.label.startswith("Your answer to Q"):
        idx = int(ta.label.split("Q")[-1]) - 1
        ta.set_value(qs[idx]["model_answer"])
r.run()
click(r, "Submit All Answers")
check(r.session_state.interview_submitted, "interview evaluated")
check(r.session_state.last_summary["avg_overall_score"] > 80, "model answers score high end-to-end")
check(any(m.label == "Overall Score" for m in r.metric), "results rendered")
check(r.session_state.last_summary["integrity"]["monitored"] is False, "no camera consent -> integrity reported as not monitored")

# 3.3b interview with camera monitoring consented and checkpoint flags recorded
click(r, "Start New Mock")
cam_cb = [c for c in r.checkbox if "camera checkpoint photos" in c.label][0]
cam_cb.set_value(True)
r.run()
check(r.session_state.camera_consent is True, "camera consent checkbox works")
qs = r.session_state.interview_questions
for ta in r.text_area:
    if ta.label.startswith("Your answer to Q"):
        ta.set_value(qs[int(ta.label.split("Q")[-1]) - 1]["model_answer"])
r.session_state.integrity_flags = {0: {"flags": [], "t": 5.0}, 1: {"flags": ["multiple_faces"], "t": 40.0}}
click(r, "Submit All Answers")
ig = r.session_state.last_summary["integrity"]
check(
    ig["monitored"] and ig["frames_checked"] == 2 and ig["score"] == 88 and ig["risk"] == "low",
    f"checkpoint flags become an integrity report: {ig}",
)
check(any(m.label == "Integrity score" for m in r.metric), "integrity report rendered in the results")

# 3.4 aptitude
nav(r, "🧮 Aptitude Round")
click(r, "Start Aptitude")
aq = r.session_state.apt_questions
for q in aq[:4]:
    [x for x in r.radio if x.key == f"apt_{r.session_state.apt_attempt}_{q['id']}"][0].set_value(q["options"][q["answer_index"]])
click(r, "Submit Test")
check(r.session_state.apt_result["score"] == 4, "aptitude graded correctly")

# 3.5 coding
nav(r, "💻 Coding Round")
[t for t in r.text_area if t.label == "Your solution"][0].set_value("def reverse_string(s):\n    return s[::-1]\n")
r.run()
click(r, "Submit & save")
check(any(m.label == "Test cases passed" and m.value == "4 / 4" for m in r.metric), "coding graded 4/4")

# 3.6 dashboard shows this user's data
nav(r, "📊 Progress Dashboard")
check(len(r.dataframe) >= 2, "dashboard shows interview + aptitude/coding history")

# 3.7 data isolation: admin sees no sessions of bob
a2 = fresh()
txt(a2, "Username").set_value("admin_uma")
txt(a2, "Password").set_value("Secret123")
click(a2, "Login")
nav(a2, "📊 Progress Dashboard")
check(any("No mock interview sessions yet" in i.value for i in a2.info), "users cannot see each other's history")

# 3.8 admin panel: stats + custom question used by a real interview
nav(a2, "🛠️ Admin Panel")
check(any(m.label == "Interview sessions" and m.value == "2" for m in a2.metric), "admin stats count sessions")
txt(a2, "Role (existing").set_value("QA Tester")
[t for t in a2.text_area if t.label == "Question"][0].set_value("What is a Python generator?")
[t for t in a2.text_area if t.label.startswith("Model answer")][0].set_value(
    "A generator yields values lazily one at a time, saving memory."
)
txt(a2, "Keywords").set_value("yield, lazy, memory")
click(a2, "Add question")
nav(a2, "🎤 Mock Interview")
[s for s in a2.selectbox if s.label == "Target role"][0].set_value("QA Tester")
[s for s in a2.selectbox if s.label == "Question type"][0].set_value("technical")
[s for s in a2.selectbox if s.label == "Difficulty"][0].set_value("all")
a2.run()
click(a2, "Start New Mock")
ids = [q["id"] for q in a2.session_state.interview_questions]
check(ids and all(i.startswith("custom_") for i in ids), f"admin-added role/question appears in interviews: {ids}")
for ta in a2.text_area:
    if ta.label.startswith("Your answer to Q"):
        ta.set_value("A generator uses yield to produce values lazily and saves memory.")
a2.run()
click(a2, "Submit All Answers")
check(a2.session_state.interview_submitted, "interview containing a custom question evaluates fine")
# 3.4 adaptive interview page (one question at a time), company selector, learning path, preferences
nav(r, "🎯 Adaptive Interview")
check(not r.exception, "adaptive page opens without an error")
[s for s in r.slider if s.label == "Number of questions"][0].set_value(3)
r.run()
[c for c in r.checkbox if "camera checkpoint photo" in c.label][0].set_value(True)  # consent given, but no photo is taken
r.run()
click(r, "Start adaptive interview")
check(r.session_state.adaptive["active"], "adaptive interview started")
seen = []
for _ in range(3):
    ad = r.session_state.adaptive
    qid = ad["step"]["next_question"]["id"]
    seen.append(qid)
    model = [q for q in bank if q["id"] == qid][0]["model_answer"]
    [ta for ta in r.text_area if ta.label == "Your answer"][0].set_value(model)
    r.run()
    click(r, "Submit")
check(len(set(seen)) == 3, "three different questions were asked")
ad = r.session_state.adaptive
check(ad["result"] is not None and ad["step"]["finished"] and len(ad["step"]["trail"]) == 3, "adaptive interview finished with a trail")
check(any(m.label == "Final level" for m in r.metric), "adaptive results are shown")
check(not r.exception, "no exception during the adaptive flow")
check(ad["result"]["summary"]["integrity"]["monitored"] is False, "camera consent without any photo is reported as not monitored")
nav(r, "📊 Progress Dashboard")
check(any(m.label == "Weakest area" for m in r.metric), "learning path shown on the dashboard")
[s for s in r.selectbox if s.label == "Feedback detail"][0].set_value("concise")
r.run()
click(r, "Save preferences")
check(
    not r.exception and services.get_preferences(r.session_state.user["id"])["feedback_detail"] == "concise",
    "preferences saved from the dashboard",
)
nav(r, "🎤 Mock Interview")
sel = [s for s in r.selectbox if s.label.startswith("Target company")][0]
for choice in ("product", "tcs"):
    sel.set_value(choice)
    r.run()
    check(not r.exception and any("usually looks for" in e.label for e in r.expander), "company insights shown for " + choice)
# 3.x redesigned home, grouped role picker, practise-for-role shortcut
nav(r, "🏠 Home")
check(any("Start here in 3 steps" in m.value for m in r.markdown), "home shows the short start-here guide")
click(r, "Open Resume Analyzer")
check(r.sidebar.radio[0].value == "📄 Resume Analyzer", "a home button opens the Resume Analyzer page")
dom = [x for x in r.selectbox if x.label.startswith("Job domain")][0]
check(len(dom.options) >= 7, f"job domains offered ({len(dom.options) - 1})")
dom.set_value("Cloud & DevOps")
r.run()
tmpl = [x for x in r.selectbox if "Job category template" in x.label][0]
check("Cloud Engineer" in tmpl.options and "Python Developer" not in tmpl.options, "role list is filtered by domain")
tmpl.set_value("Cloud Engineer")
r.run()
click(r, "Practice a mock interview for Cloud Engineer")
check(r.sidebar.radio[0].value == "🎤 Mock Interview", "practice button opens the Mock Interview page")
check([x for x in r.selectbox if x.label == "Target role"][0].value == "Cloud Engineer", "interview role is preselected from the job role")
check(any("Camera (optional)" in m.value for m in r.markdown), "camera section is on the mock interview setup screen")
print("3. app flows OK")

# ------------------------------------------------------------------ 4. real server boot
port = 8765
env = dict(os.environ)
proc = subprocess.Popen(
    [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        APP,
        "--server.headless",
        "true",
        "--server.port",
        str(port),
        "--browser.gatherUsageStats",
        "false",
    ],
    cwd=ROOT,
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
healthy = False
try:
    for _ in range(60):
        if proc.poll() is not None:
            break
        try:
            with urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=2) as resp:
                healthy = resp.read().decode().strip() == "ok"
            if healthy:
                break
        except Exception:
            time.sleep(1)
    check(healthy, "streamlit server starts and /_stcore/health returns ok")
    with urllib.request.urlopen(f"http://localhost:{port}/", timeout=5) as resp:
        check(resp.status == 200, "front page served")
finally:
    proc.terminate()
    try:
        out, _ = proc.communicate(timeout=10)
    except Exception:
        proc.kill()
        out = ""
check("Traceback" not in (out or "") and "ModuleNotFoundError" not in (out or ""), "server log has no tracebacks")
print("4. server boot OK")

print(f"All {PASSED} integration checks passed.")
