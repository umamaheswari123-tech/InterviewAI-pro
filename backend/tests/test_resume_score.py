"""Standalone resume score: rules, calibration and role suggestions.   python backend/tests/test_resume_score.py"""

import os, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or ("sqlite:///" + os.path.join(tempfile.mkdtemp(), "rs.db"))
if os.environ.get("TEST_DATABASE_URL"):  # run against a real PostgreSQL / MySQL: start from empty tables
    from modules import db as _db0

    _db0.metadata.drop_all(_db0.engine)
from modules import db, services
from modules.resume_parser import extract_skills, load_skill_taxonomy
from modules.resume_score import domain_profile, score_resume, suggest_roles

db.init_db()
P = 0


def check(c, m):
    global P
    assert c, "FAILED: " + m
    P += 1


GOOD = """JANE DOE
Hyderabad | +91 98765 43210 | jane.doe@gmail.com
GitHub: github.com/janedoe | LinkedIn: linkedin.com/in/janedoe | Portfolio: janedoe.dev
SUMMARY
Final-year B.Tech CSE student seeking a Python Developer role.
EDUCATION
B.Tech in Computer Science and Engineering, ABC Institute of Technology | 2023 - 2027 | CGPA: 8.1/10
SKILLS
Languages: Python, SQL, JavaScript, Java
Web: Flask, FastAPI, REST API, React, HTML, CSS
Data: Pandas, NumPy, Scikit-learn, MongoDB, MySQL
Tools: Git, Docker, Linux, Postman
PROJECTS
Fake Job Detector (Python, Scikit-learn, Streamlit)
- Built a text classification pipeline that reached 94% accuracy on 18000 job postings.
- Deployed the Streamlit app and reduced prediction time by 40% using cached models.
- Implemented unit tests with pytest covering 85% of the code.
Shop App (React, Node.js, MongoDB)
- Developed a shopping site with cart, checkout and authentication used by 120 test users.
- Designed REST APIs and optimized database queries, cutting page load from 3 s to 1 s.
INTERNSHIP
Data Science Intern, XYZ Tech | May 2026 - Jun 2026
- Analyzed 50000 records with Pandas and presented insights to a team of 6.
- Automated report generation and saved 5 hours of manual work every week.
CERTIFICATIONS
Python with Data Science, XYZ (2026); AI Fundamentals, IBM SkillsBuild (2026)
ACHIEVEMENTS
Won first prize in a college hackathon among 40 teams.
"""
WEAK = "Ravi Kumar\nI am a hard working student. I am responsible for many things and I worked on some projects.\nSkills: C, Java\n"
all_sk, tax = load_skill_taxonomy()


def score(t):
    return score_resume(t, extract_skills(t, all_sk), None, tax)


g, w = score(GOOD), score(WEAK)
check(g["score"] >= 85 and g["grade"] == "Excellent", f"a complete resume scores high ({g['score']})")
check(w["score"] <= 30 and w["grade"] == "Weak", f"a thin resume scores low ({w['score']})")
check(len(g["categories"]) == 6 and sum(c["max"] for c in g["categories"]) == 100, "6 categories worth 100 points")
for c in g["categories"] + w["categories"]:
    check(
        all(k["status"] in ("pass", "warn", "fail") and k["why"] and 0 <= k["points"] <= k["max"] for k in c["checks"]),
        f"{c['name']}: every check has a status, a reason and valid points",
    )
    check(
        all((k["fix"] is None) == (k["status"] == "pass") for k in c["checks"]),
        f"{c['name']}: a fix is given exactly when a check is not fully passed",
    )
check(w["top_fixes"] and len(w["top_fixes"]) <= 5, "weak resume gets up to 5 priority fixes")
check(not g["top_fixes"] or len(g["top_fixes"]) <= 5, "good resume gets few fixes")
# years, phone numbers and CGPA must not count as measurable results
nometrics = GOOD
for line in [l for l in GOOD.splitlines() if any(ch.isdigit() for ch in l) and l.startswith("-")]:
    import re

    nometrics = nometrics.replace(line, re.sub(r"\d+", "", line))
nm = score(nometrics)
metrics_check = [k for c in nm["categories"] for k in c["checks"] if k["name"] == "Measurable results"][0]
check(metrics_check["points"] <= 2, f"no results numbers -> measurable-results check fails ({metrics_check['points']})")
check(nm["score"] < g["score"], "removing the numbers lowers the score")

# the job match is calibrated: a good resume against a fitting description is no longer stuck around 35%
jd = "We are hiring a Python Developer. Required skills: Python, Flask, FastAPI, REST API, SQL, Git, Docker, OOP and unit testing."
out = services.analyze_resume(GOOD.encode(), "r.txt", jd)
check(out["result"]["final_score"] >= 70, f"fitting resume vs job description >= 70% ({out['result']['final_score']})")
weak_match = services.analyze_resume(WEAK.encode(), "w.txt", jd)["result"]["final_score"]
check(weak_match < 30, f"unfitting resume stays low ({weak_match})")
check(out["resume_score"]["score"] == g["score"], "resume score does not depend on the job description")

# target priority: description > role > domain > nothing
cats = db.list_categories()
check(services.resolve_target("", "", "", cats) is None, "no target")
check(services.resolve_target("x", "ML Engineer", "Cloud & DevOps", cats)["source"] == "job description", "JD wins")
check(services.resolve_target("", "ML Engineer", "Cloud & DevOps", cats)["source"] == "job role", "role beats domain")
check(services.resolve_target("", "", "Cloud & DevOps", cats)["source"] == "job domain", "domain alone works")
check(services.resolve_target("", "No Such Role", "", cats) is None, "unknown role -> no target")
for d in {c["domain"] for c in cats if c["domain"] != "Other"}:
    check(len(domain_profile(d, cats, all_sk)) >= 4, f"domain {d} has a skill profile")

# soft skills are not counted as missing technical skills
soft = services.analyze_resume(GOOD.encode(), "r.txt", "Need Python, SQL and strong communication and teamwork.")["result"]
check(
    "communication" not in soft["missing_skills"] and "communication" in soft["soft_skills_in_job"], "soft skills are reported separately"
)

# role suggestions
sug = suggest_roles(extract_skills(GOOD, all_sk), cats, all_sk, k=5)
check(len(sug) == 5 and sug == sorted(sug, key=lambda r: (-r["match"], r["role"])), "suggestions sorted by match")
check(
    any(r["role"] in ("Python Developer", "Backend Developer", "Full Stack Developer", "Data Scientist") for r in sug[:3]),
    f"sensible top roles: {[r['role'] for r in sug[:3]]}",
)
check(len(cats) >= 60 and len({c["domain"] for c in cats}) >= 12, f"{len(cats)} roles in {len({c['domain'] for c in cats})} domains")
from modules.resume_parser import clean_pdf_text

check(clean_pdf_text("(cid:127) Built x") == "\u2022 Built x", "PDF bullets given as (cid:127) become real bullets")
check("\uf0b7" not in clean_pdf_text("a \uf0b7 b") and "\ue000" not in clean_pdf_text("\ue000x"), "private-use icon glyphs are removed")
print(f"All {P} resume score checks passed.")
