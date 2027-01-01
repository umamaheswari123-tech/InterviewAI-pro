"""Content tests: every question, aptitude item and coding problem is complete and correct.
Run from the project root:   python backend/tests/test_content.py"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ.setdefault("DATABASE_URL", "sqlite:///" + os.path.join(__import__("tempfile").mkdtemp(), "c.db"))

from modules import coding, interview_engine as ie

PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


# ---------------------------------------------------------------- interview questions
bank = json.load(open("data/question_bank.json", encoding="utf-8"))
tax = json.load(open("data/skill_taxonomy.json", encoding="utf-8"))["categories"]
all_skills = {s for v in tax.values() for s in v}
check(len(bank) >= 60 and len({q["id"] for q in bank}) == len(bank), f"{len(bank)} unique interview questions (60+ required)")
roles = {q["role"] for q in bank}
check(len(roles) == 8, "eight roles with their own questions")
for role in roles:
    items = [q for q in bank if q["role"] == role]
    need = 12 if role in ("Python Developer", "Data Analyst", "ML Engineer", "Full Stack Developer") else 8
    check(
        len([q for q in items if q["type"] == "technical"]) >= need and any(q["type"] == "behavioral" for q in items),
        f"{role}: {need}+ technical and at least 1 behavioral question",
    )
# alias roles reuse the closest real roles' questions
for alias, spec in ie.ALIAS_ROLES.items():
    check(alias not in roles and set(spec["from"]) <= roles, f"alias role {alias} maps to real roles")
    pool = ie.role_pool(alias)
    check(
        sum(1 for q in pool if q["type"] == "technical") >= 5 and any(q["type"] == "behavioral" for q in pool),
        f"alias role {alias} has 5+ technical and a behavioral question",
    )
    check(all(q["role"] == alias for q in pool), f"alias role {alias} labels its questions")
check(set(ie.get_available_roles()) == roles | set(ie.ALIAS_ROLES), "available roles = real + alias roles")
check(len(ie.get_questions("Backend Developer", "all", 5)) == 5, "alias role returns questions")

# job role catalog (Resume Analyzer dropdown)
from modules import resume_parser as rp

catalog = json.load(open("data/job_roles.json", encoding="utf-8"))
all_sk, _t = rp.load_skill_taxonomy()
check(sum(1 for r in catalog if r["interview_role"]) >= 0.6 * len(catalog), "most roles can start a practice interview")
check(
    len(catalog) >= 60 and len({r["domain"] for r in catalog}) >= 12,
    f"{len(catalog)} roles in {len({r['domain'] for r in catalog})} domains",
)
check(len(catalog) >= 30 and len({r["name"] for r in catalog}) == len(catalog), f"{len(catalog)} unique job roles (30+ required)")
check(len({r["domain"] for r in catalog}) >= 6, "roles are grouped in 6+ domains")
for r in catalog:
    check(
        r["interview_role"] == "" or r["interview_role"] in set(ie.get_available_roles()),
        f"{r['name']}: interview role {r['interview_role']} exists (or none)",
    )
    check(len(rp.extract_skills(r["jd_text"], all_sk)) >= 6, f"{r['name']}: job description yields 6+ detectable skills")
VAGUE = "It depends on the situation. I would try to do my best, think about it carefully and learn more about it."
for q in bank:
    check(all(q.get(k) for k in ("question", "model_answer", "keywords", "skills", "role", "difficulty", "type")), f"{q['id']} complete")
    check(set(q["skills"]) <= all_skills, f"{q['id']} skill tags exist in the taxonomy")
    check(q["difficulty"] in ("easy", "medium", "hard"), f"{q['id']} difficulty value")
    good = ie.evaluate_answer(q, q["model_answer"])["overall_score"]
    weak = ie.evaluate_answer(q, VAGUE)["overall_score"]
    check(good >= 80, f"{q['id']} model answer scores {good} (needs 80+)")
    check(weak <= 45, f"{q['id']} vague answer scores {weak} (needs 45 or less)")
    words = len(q["model_answer"].split())
    check(35 <= words <= 120, f"{q['id']} model answer length {words} words")

# ---------------------------------------------------------------- aptitude
apt = json.load(open("data/aptitude_bank.json", encoding="utf-8"))
check(len(apt) >= 60 and len({a["id"] for a in apt}) == len(apt), f"{len(apt)} unique aptitude questions (60+ required)")
for cat in ("quantitative", "logical", "verbal"):
    check(sum(1 for a in apt if a["category"] == cat) >= 20, f"20+ {cat} questions")
for a in apt:
    check(len(a["options"]) == 4 and len(set(a["options"])) == 4, f"{a['id']} has 4 different options")
    check(0 <= a["answer_index"] < 4 and a["explanation"].strip(), f"{a['id']} answer index and explanation")

# ---------------------------------------------------------------- coding
sols = json.load(open("tests/fixtures/coding_solutions.json", encoding="utf-8"))
probs = coding.get_problems()
check(len(probs) >= 16 and len({p["id"] for p in probs}) == len(probs), f"{len(probs)} unique coding problems (16+ required)")
check({p["id"] for p in probs} == set(sols), "every coding problem has a reference solution in tests/fixtures")
for p in probs:
    r = coding.run_submission(p, sols[p["id"]])
    check(
        not r.get("error") and r["passed"] == r["total"] and r["total"] >= 3,
        f"{p['id']} reference solution passes all {r.get('total')} tests",
    )
    bad = coding.run_submission(p, f"def {p['function']}(*a):\n    return None\n")
    check(bad["passed"] < bad["total"], f"{p['id']} a wrong answer does not pass")
    check(p["starter"].startswith(f"def {p['function']}("), f"{p['id']} starter code names the function")

# ---------------------------------------------------------------- resume level -> question order
from modules.resume_link import build_weights, infer_level, rank_questions

check(infer_level("B.Tech student, internship at CodSoft", {"degrees": ["B.Tech"]})[0] == "fresher", "student resume -> fresher")
check(infer_level("Backend engineer with 4 years of experience in Django")[0] == "experienced", "4 years -> experienced")
check(infer_level("Over 1 year of experience as an intern")[0] == "fresher", "1 year -> fresher")
check(infer_level("")[0] == "fresher", "empty text -> fresher (safe default)")
pool = [q for q in bank if q["role"] == "Python Developer" and q["type"] == "technical"]
import random

w = build_weights(["python"], [])
for seed in range(5):
    f, _ = rank_questions(pool, w, 4, rng=random.Random(seed), level="fresher")
    e, _ = rank_questions(pool, w, 4, rng=random.Random(seed), level="experienced")
    order = {"easy": 0, "medium": 1, "hard": 2}
    check(
        sum(order[q["difficulty"]] for q in f) <= sum(order[q["difficulty"]] for q in e),
        f"fresher gets easier questions than experienced (seed {seed})",
    )

print(f"All {PASSED} content checks passed.")
