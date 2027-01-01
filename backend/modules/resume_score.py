"""Standalone resume quality score (0-100). No job description, role or domain is needed.

    score_resume(text, skills, profile=None, taxonomy=None) -> {
        "score": 0-100, "grade": "Excellent|Good|Needs improvement|Weak", "summary": str,
        "categories": [{"name", "score", "max", "checks": [{"name", "status", "points", "max", "why", "fix"}]}],
        "top_fixes": [str, ...] }

    suggest_roles(resume_skills, categories, k=6)   -> roles (and domains) that fit the resume best
    domain_profile(domain, categories)              -> the typical skills of a job domain

Every check is a plain rule (contact details, standard sections, skills, action verbs, numbers,
length, readability) with a reason and a fix, so the score is fully explainable. It is practice
feedback in the style of online resume checkers; it is NOT how any employer's ATS scores a resume.
"""

import re
from collections import Counter

ACTION_VERBS = {
    "built",
    "developed",
    "designed",
    "implemented",
    "created",
    "led",
    "improved",
    "optimized",
    "optimised",
    "automated",
    "deployed",
    "analyzed",
    "analysed",
    "trained",
    "reduced",
    "increased",
    "engineered",
    "integrated",
    "managed",
    "launched",
    "tested",
    "collaborated",
    "delivered",
    "achieved",
    "organized",
    "organised",
    "architected",
    "configured",
    "migrated",
    "refactored",
    "mentored",
    "presented",
    "researched",
    "evaluated",
    "streamlined",
    "resolved",
    "debugged",
    "maintained",
    "documented",
    "coordinated",
    "initiated",
    "secured",
    "scaled",
    "monitored",
    "executed",
    "published",
    "won",
    "contributed",
    "drafted",
    "validated",
    "modeled",
    "modelled",
    "visualized",
    "extracted",
    "cleaned",
    "processed",
    "benchmarked",
    "containerized",
    "fine-tuned",
    "established",
    "spearheaded",
    "enhanced",
    "accelerated",
    "simplified",
    "generated",
    "identified",
    "constructed",
    "programmed",
    "wrote",
    "supported",
    "administered",
    "applied",
    "completed",
    "conducted",
    "demonstrated",
    "explored",
    "prepared",
}
WEAK_PHRASES = [r"\bresponsible for\b", r"\bworked on\b", r"\bhelped (?:with|in)\b", r"\bduties (?:included|include)\b", r"\btasked with\b"]
BUZZWORDS = [
    r"\bhard[- ]?working\b",
    r"\bteam player\b",
    r"\bself[- ]?motivated\b",
    r"\bpassionate\b",
    r"\bdynamic\b",
    r"\bresults?[- ]oriented\b",
    r"\bgo[- ]getter\b",
    r"\bquick learner\b",
]

# a heading line is short and holds one of these words
SECTION_WORDS = {
    "education": r"education|academics?|qualifications?|academic (?:details|background|profile)",
    "skills": r"skills?|technologies|technical proficiency|tech stack|tools",
    "projects": r"projects?",
    "experience": r"experience|internships?|work history|employment|training",
    "summary": r"summary|objective|profile|about me|career objective",
    "extras": r"certifications?|certificates?|achievements?|awards?|courses?|accomplishments?|publications?|extracurricular",
}
# bounded lengths keep every pattern in this file linear-time (an unbounded "[\w.+-]+@" is quadratic on a long line)
_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,4}")
# Phone numbers: a bounded run of digits and separators (linear time, no nested optional groups, so it cannot
# freeze on a long line of digits), accepted when it holds 10-13 digits.
_PHONE_CAND = re.compile(r"(?<!\d)\+?\(?\d[\d\s().-]{7,18}\d(?!\d)")


def _phone_matches(text):
    return [m for m in _PHONE_CAND.finditer(text) if 10 <= len(re.sub(r"\D", "", m.group())) <= 13]


def has_phone(text):
    return bool(_phone_matches(text))


def strip_phones(line):
    for m in reversed(_phone_matches(line)):
        line = line[: m.start()] + " " + line[m.end() :]
    return line


_BULLET = re.compile(r"^\s*(?:[•●▪◦■□▶►·‣⁃]\s*\S|(?:[\-*–—]|\d{1,2}[.)])\s+\S)")
_LEAD = re.compile(r"^[\s•●▪◦■□▶►·‣⁃\-*–—]*(?:\d{1,2}[.)]\s+)?")
_METRIC = re.compile(
    r"\b\d{1,9}(?:\.\d{1,3})?\s?(?:%|x\b|k\b|\+|percent|ms\b|users?\b|records?\b|samples?\b|rows?\b|requests?\b)"
    r"|\b\d{2,9}\b"
)


def _lines(text):
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


def _headings(lines):
    found = set()
    for ln in lines:
        low = ln.lower().strip(" :-–|•●▪*#")
        if len(low) > 45 or len(low.split()) > 5:
            continue
        for name, pat in SECTION_WORDS.items():
            if re.search(r"\b(?:" + pat + r")\b", low):
                found.add(name)
    return found


_NOT_ACHIEVEMENT = re.compile(
    r"@|https?://|www\.|linkedin|github|\bcgpa\b|\bgpa\b|\bpercentage\b|\bintermediate\b|\bssc\b|\bhsc\b|"
    r"junior college|\bschool\b|\buniversity\b|\binstitute\b|\bb\.?tech\b|\bdegree\b|\bcertif",
    re.I,
)
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def _is_phone_only(line):
    m = _PHONE_CAND.fullmatch(line.strip())
    return bool(m) and 10 <= len(re.sub(r"\D", "", line)) <= 13


def _achievement_numbers(lines):
    """Numbers that describe results (accuracy, users, speed-up, size) - not years, phone numbers, CGPA or marks."""
    found = []
    for ln in lines:
        if len(ln.split()) < 5 or _NOT_ACHIEVEMENT.search(ln) or _is_phone_only(ln):
            continue
        cleaned = _YEAR.sub(" ", strip_phones(ln))
        found += _METRIC.findall(cleaned)
    return found


def _check(name, points, max_points, why, fix, partial=True):
    points = max(0.0, min(float(points), float(max_points)))
    if points >= max_points - 1e-9:
        status = "pass"
    elif points <= 1e-9 or not partial:
        status = "fail"
    else:
        status = "warn"
    return {
        "name": name,
        "status": status,
        "points": round(points, 1),
        "max": max_points,
        "why": why,
        "fix": None if status == "pass" else fix,
    }


def _category(name, checks):
    return {"name": name, "score": round(sum(c["points"] for c in checks), 1), "max": sum(c["max"] for c in checks), "checks": checks}


def score_resume(text, skills, profile=None, taxonomy=None):
    text = text or ""
    low = text.lower()
    lines = _lines(text)
    words = re.findall(r"[A-Za-z0-9+#.']+", text)
    n_words = len(words)
    heads = _headings(lines)
    profile = profile or {}
    skills = list(skills or [])

    # ------------------------------------------------------------ contact & online presence (15)
    has_email = bool(_EMAIL.search(text))
    has_phone_ = has_phone(text)
    has_linkedin = "linkedin" in low
    has_github = "github" in low or "gitlab" in low or "portfolio" in low or bool(re.search(r"https?://|www\.", low))
    contact = _category(
        "Contact & online presence",
        [
            _check(
                "Email address",
                4 if has_email else 0,
                4,
                "Recruiters and ATS software need an email to reach you.",
                "Add a professional email (name based, no nicknames) at the top.",
            ),
            _check("Phone number", 4 if has_phone_ else 0, 4, "Many recruiters call first.", "Add your phone number at the top."),
            _check(
                "LinkedIn profile",
                3 if has_linkedin else 0,
                3,
                "Recruiters check LinkedIn to verify your profile.",
                "Add your LinkedIn URL.",
            ),
            _check(
                "GitHub / portfolio link",
                4 if has_github else 0,
                4,
                "For technical roles, recruiters look at your code and live projects.",
                "Add your GitHub (or portfolio) link and keep 2-3 good repositories pinned.",
            ),
        ],
    )

    # ------------------------------------------------------------ sections (20)
    def sec(name, label, pts, why, fix, alt=None):
        ok = name in heads or (alt is not None and re.search(alt, low) is not None and name in heads)
        return _check(label, pts if ok else 0, pts, why, fix)

    sections = _category(
        "Sections & structure",
        [
            sec(
                "education",
                "Education section",
                5,
                "Every parser and recruiter looks for your education first (freshers).",
                "Add a clearly named 'Education' heading with degree, college, year and CGPA.",
            ),
            sec(
                "skills",
                "Skills section",
                5,
                "A dedicated skills list is what ATS keyword matching reads.",
                "Add a 'Skills' (or 'Technical Skills') section grouped by type: languages, tools, databases.",
            ),
            sec(
                "projects",
                "Projects section",
                4,
                "Projects prove your skills, especially if you are a fresher.",
                "Add a 'Projects' section with 2-4 projects: what you built, the tools used and the result.",
            ),
            sec(
                "experience",
                "Experience / internship / training",
                3,
                "Shows real work. Internships and training count.",
                "Add internships, training or freelance work under 'Experience' or 'Internship'.",
            ),
            sec(
                "summary",
                "Summary or objective",
                2,
                "Two lines at the top tell the reader your target role.",
                "Add a 2-line summary: your role, top skills and what you are looking for.",
            ),
            sec(
                "extras",
                "Certifications / achievements",
                1,
                "Shows initiative beyond the syllabus.",
                "Add a 'Certifications' or 'Achievements' section if you have any.",
            ),
        ],
    )

    # ------------------------------------------------------------ skills (20)
    n_sk = len(skills)
    n_cat = len({c for c, items in (_cat_map(skills, taxonomy)).items()}) if taxonomy else (1 if n_sk else 0)
    skills_cat = _category(
        "Skills",
        [
            _check(
                "Number of recognised skills",
                10 * min(1.0, n_sk / 12),
                10,
                "ATS and recruiters filter by skill keywords.",
                f"Only {n_sk} recognised skills. Aim for 12 or more real skills (languages, frameworks, databases, tools).",
            ),
            _check(
                "Variety of skills",
                6 * min(1.0, n_cat / 3),
                6,
                "A mix of languages, tools and concepts shows range.",
                "List skills from at least 3 groups: for example language + database + tools/cloud.",
            ),
            _check(
                "Focused, not stuffed",
                4 if n_sk <= 45 else 0,
                4,
                "Very long skill lists look like keyword stuffing.",
                "Keep only skills you can answer questions about in an interview.",
            ),
        ],
    )

    # ------------------------------------------------------------ content (25)
    verbs_used = {w.lower() for w in words} & ACTION_VERBS
    stripped = [_LEAD.sub("", ln) for ln in lines]
    first_words = [ln.split()[0].lower().strip(".,:;") for ln in stripped if len(ln.split()) >= 4]
    start_verbs = sum(1 for w in first_words if w in ACTION_VERBS)
    metrics = _achievement_numbers(lines)
    bullets = sum(1 for ln in lines if _BULLET.match(ln))
    weak = sum(len(re.findall(p, low)) for p in WEAK_PHRASES)
    buzz = sum(len(re.findall(p, low)) for p in BUZZWORDS)
    first_person = len(re.findall(r"\b(?:i am|i have|i was|my name is|i worked)\b", low))
    content = _category(
        "Content quality",
        [
            _check(
                "Action verbs",
                8 * min(1.0, max(len(verbs_used) / 6, start_verbs / 5)),
                8,
                "Strong verbs (built, developed, optimized) make achievements concrete.",
                "Start each bullet with an action verb such as built, developed, implemented, optimized, deployed.",
            ),
            _check(
                "Measurable results",
                8 * min(1.0, len(metrics) / 4),
                8,
                "Numbers (accuracy %, users, speed-up, dataset size) prove impact.",
                "Add 4+ numbers: model accuracy, number of users or records, % improvement, response time.",
            ),
            _check(
                "Bullet points",
                4 * min(1.0, max(bullets / 6, start_verbs / 6)),
                4,
                "Short bullets are easier to scan than paragraphs.",
                "Write project and experience details as 2-4 short bullets each.",
            ),
            _check(
                "No weak phrases",
                3 if weak == 0 else (1.5 if weak <= 2 else 0),
                3,
                "Phrases like 'responsible for' or 'worked on' hide what you actually did.",
                "Replace 'responsible for / worked on' with what you built and the result.",
            ),
            _check(
                "No buzzwords or 'I' sentences",
                2 if (buzz + first_person) <= 1 else 0,
                2,
                "Words like 'hard-working' or 'team player' say nothing without proof.",
                "Remove buzzwords and 'I am / I have' sentences; show the skill through a project instead.",
            ),
        ],
    )

    # ------------------------------------------------------------ length & readability (15)
    if 300 <= n_words <= 800:
        len_pts = 7
    elif 200 <= n_words < 300 or 800 < n_words <= 1000:
        len_pts = 4
    elif 120 <= n_words < 200 or 1000 < n_words <= 1300:
        len_pts = 2
    else:
        len_pts = 0
    body = [ln for ln in lines if len(ln.split()) >= 4]
    avg_len = (sum(len(ln.split()) for ln in body) / len(body)) if body else 0
    long_lines = sum(1 for ln in lines if len(ln.split()) > 60)
    readability = _category(
        "Length & readability",
        [
            _check(
                "Resume length",
                len_pts,
                7,
                f"Your resume has {n_words} words; recruiters spend seconds on a first read.",
                "Aim for 300-800 words: one page for freshers, two for experienced candidates.",
            ),
            _check(
                "Short, scannable lines",
                4 if 0 < avg_len <= 24 else (2 if 0 < avg_len <= 32 else 0),
                4,
                "Long sentences are skipped by busy readers.",
                "Keep each bullet under about 20 words.",
            ),
            _check(
                "No large text blocks",
                4 if long_lines == 0 else (2 if long_lines == 1 else 0),
                4,
                "A big paragraph is hard to scan.",
                "Break paragraphs into bullets.",
            ),
        ],
    )

    # ------------------------------------------------------------ education details (5)
    has_degree = bool(profile.get("degrees")) or bool(
        re.search(r"b\.?\s?tech|b\.?e\b|bca|mca|mba|m\.?\s?tech|b\.?sc|diploma|bachelor|master", low)
    )
    has_marks = profile.get("cgpa") is not None or bool(re.search(r"cgpa|gpa|\d{2}(?:\.\d+)?\s?%", low))
    has_year = bool(re.search(r"\b(?:19|20)\d{2}\b", text))
    edu = _category(
        "Education details",
        [
            _check(
                "Degree named",
                2 if has_degree else 0,
                2,
                "Your degree is the first filter for many campus roles.",
                "Write the full degree name, for example B.Tech in Computer Science and Engineering.",
            ),
            _check(
                "CGPA / percentage and year",
                (1.5 if has_marks else 0) + (1.5 if has_year else 0),
                3,
                "Campus recruiters check cut-offs and graduation year.",
                "Add your CGPA or percentage and your year of passing.",
            ),
        ],
    )

    categories = [contact, sections, skills_cat, content, readability, edu]
    total = round(sum(c["score"] for c in categories))
    if total >= 85:
        grade = "Excellent"
    elif total >= 70:
        grade = "Good"
    elif total >= 50:
        grade = "Needs improvement"
    else:
        grade = "Weak"
    losses = []
    for c in categories:
        for k in c["checks"]:
            lost = k["max"] - k["points"]
            if lost > 0.4 and k["fix"]:
                losses.append((lost, k["fix"]))
    losses.sort(key=lambda x: -x[0])
    top = [f for _, f in losses[:5]]
    summary = {
        "Excellent": "Very strong resume. Only small polish is left.",
        "Good": "Good resume. A few fixes will lift your score further.",
        "Needs improvement": "The basics are there but several important items are missing or weak.",
        "Weak": "Important parts are missing. Fix the items below first.",
    }[grade]
    return {"score": total, "grade": grade, "summary": summary, "categories": categories, "top_fixes": top}


def _cat_map(skills, taxonomy):
    out = {}
    for cat, items in (taxonomy or {}).items():
        hit = [s for s in skills if s in set(items)]
        if hit:
            out[cat] = hit
    return out


# ---------------------------------------------------------------------- roles and domains
def _role_skills(categories, all_skills):
    from modules.resume_parser import extract_skills

    return [(c, extract_skills(c["jd_text"], all_skills)) for c in categories]


def suggest_roles(resume_skills, categories, all_skills, k=6):
    """Rank every known job role by how much of its skill list the resume already covers."""
    have = set(resume_skills)
    rows = []
    for c, sk in _role_skills(categories, all_skills):
        if not sk:
            continue
        hit = [s for s in sk if s in have]
        rows.append(
            {
                "role": c["name"],
                "domain": c.get("domain", "Other"),
                "interview_role": c.get("interview_role", ""),
                "match": round(100 * len(hit) / len(sk)),
                "matched": hit,
                "missing": [s for s in sk if s not in have][:6],
            }
        )
    rows.sort(key=lambda r: (-r["match"], r["role"]))
    return rows[:k]


def domain_profile(domain, categories, all_skills, limit=14):
    """Typical skills of a domain = skills that appear in several of its roles (most common first)."""
    roles = [(c, sk) for c, sk in _role_skills([c for c in categories if c.get("domain") == domain], all_skills)]
    count = Counter(s for _, sk in roles for s in sk)
    if not count:
        return []
    import math

    need = max(2, math.ceil(0.4 * len(roles))) if len(roles) >= 3 else 1
    common = [s for s, n in count.most_common() if n >= need][:limit]
    if len(common) < 6:  # small domains: top up with the next most common skills
        common += [s for s, _ in count.most_common() if s not in common][: 8 - len(common)]
    return common
