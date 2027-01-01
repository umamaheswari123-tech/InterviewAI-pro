"""ATS-style resume improvement tips (rule based, offline, explainable).

    improvement_tips(resume_text, missing_skills=None) -> {"score": 0-100, "tips": [{"level", "tip"}]}

level: "good" (already fine) | "improve" (worth fixing) | "missing" (important gap).
These are simple, transparent checks (contact details, standard sections, length, numbers in
achievements, action verbs); they are NOT how any specific employer's ATS scores a resume.
"""

import re

ACTION_VERBS = {
    "built",
    "developed",
    "designed",
    "implemented",
    "created",
    "led",
    "improved",
    "optimized",
    "automated",
    "deployed",
    "analyzed",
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
}
SECTIONS = {
    "education": r"\beducation\b|\bacademics?\b|\bqualification",
    "skills": r"\bskills?\b|\btechnologies\b|\btechnical proficiency",
    "projects": r"\bprojects?\b",
    "experience or internship": r"\bexperience\b|\binternship\b|\bwork history\b",
    "certifications": r"\bcertifications?\b|\bcertificates?\b|\bcourses?\b",
}


def improvement_tips(text, missing_skills=None):
    text = text or ""
    low = text.lower()
    words = re.findall(r"[A-Za-z0-9+#.]+", text)
    tips, points, total = [], 0, 0

    def rule(ok, weight, good, bad, level="improve"):
        nonlocal points, total
        total += weight
        if ok:
            points += weight
            tips.append({"level": "good", "tip": good})
        else:
            tips.append({"level": level, "tip": bad})

    rule(
        re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text), 10, "Email address found.", "Add a professional email address at the top.", "missing"
    )
    rule(re.search(r"(?:\+?\d[\d\s-]{8,}\d)", text), 8, "Phone number found.", "Add a phone number so recruiters can reach you.", "missing")
    rule(
        "linkedin.com" in low or "github.com" in low or "github" in low,
        8,
        "LinkedIn/GitHub link found.",
        "Add your GitHub (and LinkedIn) link; recruiters for technical roles look at project code.",
    )
    for name, pattern in SECTIONS.items():
        rule(
            re.search(pattern, low),
            8,
            f"'{name.title()}' section found.",
            f"Add a clearly named '{name.title()}' section; many parsers look for standard headings.",
            "missing" if name in ("education", "skills", "projects") else "improve",
        )
    n = len(words)
    rule(
        250 <= n <= 900,
        10,
        f"Length looks reasonable ({n} words).",
        f"Resume has {n} words; aim for roughly 250-900 (one page for freshers).",
    )
    numbers = re.findall(r"\b\d+(?:\.\d+)?\s?(?:%|x|k|\+)|\b\d{2,}\b", text)
    rule(
        len(numbers) >= 3,
        10,
        "Uses numbers/metrics in the content.",
        "Add measurable results (accuracy %, users, speed-up, dataset size) to your project bullets.",
    )
    verbs = {w.lower() for w in words} & ACTION_VERBS
    rule(
        len(verbs) >= 4,
        10,
        "Uses strong action verbs.",
        "Start bullets with action verbs such as built, developed, implemented, optimized, deployed.",
    )
    rule(
        not re.search(r"\b(i am|i have|my name is|responsible for)\b", low),
        4,
        "No weak first-person phrasing.",
        "Avoid 'I am...' / 'responsible for...'; write short impact-focused bullets.",
    )
    if missing_skills:
        tips.append(
            {
                "level": "improve",
                "tip": "For this job description, add (only if you genuinely have them) or learn: " + ", ".join(missing_skills[:8]) + ".",
            }
        )
    score = round(100 * points / total) if total else 0
    order = {"missing": 0, "improve": 1, "good": 2}
    tips.sort(key=lambda t: order[t["level"]])
    return {"score": score, "tips": tips}
