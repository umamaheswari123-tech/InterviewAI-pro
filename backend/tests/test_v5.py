"""
Tests for the v5 additions (auth, database, resume link, resources, aptitude).
Run from the project root:   python3 tests/test_v5.py
Uses a temporary SQLite database, so your real data/interviewai.db is never touched.
"""
import os
import sys
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or ("sqlite:///" + os.path.join(_tmp, "test.db"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import db, auth, aptitude, resources, coding, resume_entities
from modules.resume_link import build_weights, rank_questions, question_hits

PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


if os.environ.get("TEST_DATABASE_URL"):
    db.metadata.drop_all(db.engine)  # clean slate on the dedicated TEST database
db.init_db()

# ---- auth ----
h = auth.hash_password("abc12345")
check(h != "abc12345" and h.startswith("pbkdf2_sha256$"), "password is hashed")
check(auth.verify_password("abc12345", h), "correct password verifies")
check(not auth.verify_password("wrong", h), "wrong password rejected")
check(auth.hash_password("abc12345") != h, "salt makes each hash unique")
check(auth.validate_registration("ab", "abc12345", "abc12345"), "short username rejected")
check(auth.validate_registration("validuser", "abcdefgh", "abcdefgh"), "password without number rejected")
check(auth.validate_registration("validuser", "abc12345", "abc12346"), "mismatched confirm rejected")
check(auth.validate_registration("validuser", "abc12345", "abc12345") is None, "valid registration passes")

u1, e1 = auth.register("Alice", "abc12345", "abc12345")
check(u1 and u1["role"] == "admin" and u1["username"] == "alice", "first user is admin, username lowercased")
u2, e2 = auth.register("bob", "abc12345", "abc12345")
check(u2 and u2["role"] == "user", "second user is normal user")
u3, e3 = auth.register("ALICE", "abc12345", "abc12345")
check(u3 is None and "taken" in e3, "duplicate username rejected case-insensitively")
check(auth.login("alice", "abc12345")["id"] == u1["id"], "login works")
check(auth.login("alice", "nope") is None and auth.login("ghost", "x") is None, "bad login rejected")
check("password_hash" not in auth.login("bob", "abc12345"), "login result has no hash")

# ---- per-user isolation ----
summary = {"avg_overall_score": 70.0, "avg_relevance": 65.0, "avg_keyword_coverage": 60.0,
           "avg_confidence": 75.0, "avg_clarity": 80.0}
evals = [{"missed_keywords": ["join", "index"]}, {"missed_keywords": ["join"]}]
db.add_session(u1["id"], "Python Developer", summary, evals)
check(len(db.get_sessions(u1["id"])) == 1, "alice has 1 session")
check(db.get_sessions(u2["id"]) == [], "bob cannot see alice's sessions")
check(resources.aggregate_missed(db.get_sessions(u1["id"]))[0] == ("join", 2), "missed concepts aggregated")

# ---- aptitude ----
qs = aptitude.get_aptitude_questions("all", 60)
check(len(qs) == 60, "60 aptitude questions available")
perfect = aptitude.grade(qs, {q["id"]: q["answer_index"] for q in qs})
check(perfect["score"] == 60 and perfect["percent"] == 100.0, "perfect score graded")
none = aptitude.grade(qs, {})
check(none["score"] == 0, "unanswered scores zero")
q10 = aptitude.get_aptitude_questions("verbal", 10)
check(all(q["category"] == "verbal" for q in q10), "category filter works")
db.add_aptitude_result(u2["id"], "verbal", 7, 10, [])
check(db.get_aptitude_results(u2["id"])[0]["percent"] == 70.0, "aptitude result saved per user")
check(db.get_aptitude_results(u1["id"]) == [], "aptitude results isolated")

# ---- custom questions / categories ----
db.add_question("Python Developer", "technical", "medium", "What is a generator?",
                "Generators yield values lazily.", ["yield", "lazy", " "], created_by=u1["id"])
cq = db.get_custom_questions("Python Developer")
check(len(cq) == 1 and cq[0]["keywords"] == ["yield", "lazy"], "custom question stored, blank keyword dropped")
check(db.get_custom_questions("Data Analyst") == [], "role filter works")
db.set_question_active(1, False)
check(db.get_custom_questions("Python Developer") == [], "deactivated question hidden")
check(len(db.list_categories()) >= 3, "default job categories seeded")
check(db.add_category("Backend Dev", "Python, SQL") and not db.add_category("Backend Dev", "x"),
      "category added once, duplicate refused")

# ---- stats ----
st = db.get_stats()
check(st["users"] == 2 and st["sessions"] == 1 and st["aptitude_attempts"] == 1, "stats counts correct")

# ---- resume -> interview link ----
pool = [
    {"id": "a", "question": "Explain SQL joins", "model_answer": "joins combine tables", "keywords": ["join"]},
    {"id": "b", "question": "What is polymorphism?", "model_answer": "many forms", "keywords": ["oop"]},
    {"id": "c", "question": "How does Git branching work?", "model_answer": "pointers", "keywords": ["branch"]},
    {"id": "d", "question": "Describe a conflict", "model_answer": "use STAR", "keywords": []},
]
w = build_weights(["python"], ["sql", "git"])
check(w == {"python": 1, "sql": 2, "git": 2}, "missing skills weigh more")
check(question_hits(pool[0], w)[0] == 2 and question_hits(pool[1], w)[0] == 0, "skill hits counted")
sel, n_t = rank_questions(pool, w, 3)
check(n_t == 2 and {q["id"] for q in sel[:2]} == {"a", "c"}, "resume-relevant questions come first")
check(len(sel) == 3, "fills remaining slots with other questions")
check(question_hits({"question": "digital marketing"}, {"git": 2})[0] == 0, "no substring false positive (git in digital)")
check(question_hits({"question": "I use C++ daily"}, {"c++": 1})[0] == 1, "c++ matched")

# ---- resources ----
check(resources.get_resources("python")[0]["url"].startswith("https://"), "curated link returned")
check("google.com/search" in resources.get_resources("zzz-unknown-topic")[0]["url"], "fallback search link")
check(resources.practice_topics([{"missed_keywords": ["join"]}], ["docker"])[:2] == ["join", "docker"],
      "practice topics = missed concepts then missing skills")

# ---- coding round ----
SOL = "def factorial(n):\n    r = 1\n    for i in range(2, n + 1):\n        r *= i\n    return r\n"
p3 = coding.get_problem("C03")
r_ok = coding.run_submission(p3, SOL)
check(r_ok["ok"] and r_ok["passed"] == r_ok["total"] == 4, "correct solution passes all cases")
r_bad = coding.run_submission(p3, "def factorial(n):\n    return 1\n")
check(r_bad["passed"] == 2 and r_bad["percent"] == 50.0, "wrong solution gets partial credit")
check("Time limit" in coding.run_submission(p3, "def factorial(n):\n    while True:\n        pass\n")["error"],
      "infinite loop is stopped by the time limit")
check("not allowed" in coding.run_submission(p3, "import os\ndef factorial(n):\n    return 1\n")["error"],
      "forbidden import blocked")
check("not allowed" in coding.run_submission(p3, "def factorial(n):\n    return eval('1')\n")["error"],
      "eval blocked")
check("Syntax error" in coding.run_submission(p3, "def factorial(n)\n    return 1\n")["error"],
      "syntax error reported")
db.add_aptitude_result(u1["id"], "coding", 3, 4, [])
st2 = db.get_stats()
check(st2["coding_attempts"] == 1 and st2["aptitude_attempts"] == 1, "coding counted separately from aptitude in stats")

# ---- resume entities (works with or without spaCy) ----
prof = resume_entities.extract_profile(
    "B.Tech in CSE, Visvodaya Institute of Technology, 2023-2027, CGPA: 7.75")
check(prof["cgpa"] == 7.75 and any("B.Tech" in d for d in prof["degrees"]) and 2027 in prof["years"],
      "degree, CGPA and years extracted")
check(resume_entities.extract_profile("")["degrees"] == [], "empty text handled")


# ---- login lockout, password change, admin bootstrap, migration, question edit ----
lk, _ = auth.register("lockme", "abc12345", "abc12345")
for _ in range(db.LOCKOUT_THRESHOLD):
    auth.login_with_status("lockme", "wrong")
user_, err_ = auth.login_with_status("lockme", "abc12345")
check(user_ is None and "Too many" in err_, "account locks after repeated failures, even for the right password")
check(db.get_lock_status("lockme") >= 1, "lock status reports minutes remaining")
db.set_password_hash(lk["id"], auth.hash_password("abc12345"))   # also clears the lock
check(auth.login("lockme", "abc12345") is not None, "password reset clears the lock")
check(auth.change_password("lockme", "bad", "newpass123") and auth.change_password("lockme", "abc12345", "short"),
      "change_password validates old + new password")
check(auth.change_password("lockme", "abc12345", "newpass123") is None and auth.login("lockme", "newpass123"),
      "password changed")
os.environ["ADMIN_USERNAME"] = "theboss"
check(auth.register("randomguy", "abc12345", "abc12345")[0]["role"] == "user"
      and auth.register("theboss", "abc12345", "abc12345")[0]["role"] == "admin",
      "ADMIN_USERNAME makes only that account the admin")
del os.environ["ADMIN_USERNAME"]
import sqlalchemy as _sa
_old = _sa.create_engine("sqlite:///" + os.path.join(_tmp, "old.db"))
with _old.begin() as _c:
    _c.execute(_sa.text("CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(40), email VARCHAR(120), "
                        "password_hash VARCHAR(300), role VARCHAR(10), created_at VARCHAR(20))"))
_real_engine = db.engine
db.engine = _old
db._migrate()
check({"failed_logins", "locked_until"} <= {c["name"] for c in _sa.inspect(_old).get_columns("users")},
      "older databases are migrated to the new columns")
db.engine = _real_engine
db.add_question("Python Developer", "technical", "easy", "Q old?", "old answer", ["a"])
qid_ = [q for q in db.list_questions() if q["question"] == "Q old?"][0]["id"]
db.update_question(qid_, "Python Developer", "behavioral", "hard", "Q new?", "new answer", ["x", "y"])
upd = [q for q in db.list_questions() if q["id"] == qid_][0]
check(upd["question"] == "Q new?" and upd["type"] == "behavioral" and upd["keywords"] == ["x", "y"], "question edit persisted")
check(db.get_session(u1["id"], 1) is not None and db.get_session(u1["id"] + 999, 1) is None,
      "get_session is scoped to the owning user")

# ---- DATABASE_URL driver normalisation ----
for raw, expect in [("postgresql://u:p@h/db", "postgresql+psycopg2://u:p@h/db"),
                    ("postgres://u:p@h/db", "postgresql+psycopg2://u:p@h/db"),
                    ("mysql://u:p@h/db", "mysql+pymysql://u:p@h/db")]:
    _saved = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = raw
    check(db._database_url() == expect, f"{raw.split(':')[0]} URL gets an explicit driver")
    os.environ["DATABASE_URL"] = _saved

# ---- delete user removes everything ----
db.delete_user(u2["id"])
check(db.get_user("bob") is None and db.get_aptitude_results(u2["id"]) == [], "delete_user removes user data")

print(f"All {PASSED} v5 checks passed.")
