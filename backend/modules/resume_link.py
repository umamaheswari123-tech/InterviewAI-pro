"""
Resume -> Mock Interview link (v5)
==================================
Re-ranks the question pool so that questions mentioning skills from the candidate's
resume-vs-job-description analysis come first. Skills the candidate is MISSING get a
higher weight than skills they already have, so the interview targets the gaps.
"""

import random
import re


def _skill_pattern(skill):
    return re.compile(r"(?<![A-Za-z0-9+#])" + re.escape(skill.lower()) + r"(?![A-Za-z0-9+#])")


def build_weights(matched_skills, missing_skills):
    """missing JD skills weigh 2, matched JD skills weigh 1."""
    weights = {}
    for s in matched_skills or []:
        weights[s.lower()] = 1
    for s in missing_skills or []:
        weights[s.lower()] = 2
    return weights


def _blob(q):
    kws = q.get("keywords", []) or []
    if isinstance(kws, str):
        kws = [kws]
    parts = [str(q.get("question", "")), str(q.get("model_answer", ""))] + [str(k) for k in kws]
    return " ".join(parts).lower()


def question_hits(q, weights):
    """Return (score, [skills hit]) for one question. A skill counts if the question is explicitly
    tagged with it (the `skills` list in the question bank) or the skill is mentioned in its text."""
    blob = _blob(q)
    tags = {str(t).lower() for t in (q.get("skills") or [])}
    score, hit = 0, []
    for skill, w in weights.items():
        if skill in tags or _skill_pattern(skill).search(blob):
            score += w
            hit.append(skill)
    return score, hit


_YEARS_EXP = re.compile(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:\w+\s+)?experience", re.I)
_DIFFICULTY_ORDER = {
    "fresher": {"easy": 0, "medium": 1, "hard": 2},
    "experienced": {"hard": 0, "medium": 1, "easy": 2},
}


def infer_level(resume_text, profile=None):
    """'fresher' or 'experienced', from the resume text and the education profile.

    Simple rule: 2 or more years of work experience written in the resume -> experienced.
    Everything else (students, final-year B.Tech, internships only) -> fresher.
    Returns (level, reason) so the app can show why."""
    years = [float(m) for m in _YEARS_EXP.findall(resume_text or "")]
    if years and max(years) >= 2:
        return "experienced", f"the resume mentions {max(years):g} years of experience"
    degrees = (profile or {}).get("degrees") or []
    if degrees:
        return "fresher", "a degree (" + ", ".join(degrees[:2]) + ") is listed and no 2+ years of work experience was found"
    return "fresher", "no 2+ years of work experience was found"


def rank_questions(pool, weights, n, rng=None, level=None):
    """Pick n questions. Resume-relevant ones first (highest score first), then random fill.
    With level='fresher' easier questions come first among equals, with 'experienced' harder ones.
    Returns (selected_questions, number_that_matched_resume_skills)."""
    rng = rng or random
    pool = list(pool)
    rng.shuffle(pool)  # random tie-breaking
    order = _DIFFICULTY_ORDER.get(level or "", {})
    pref = lambda q: order.get(q.get("difficulty", "medium"), 1)       # noqa: E731
    scored = [(question_hits(q, weights), q) for q in pool]
    targeted = sorted([x for x in scored if x[0][0] > 0], key=lambda x: (-x[0][0], pref(x[1])))
    others = sorted([x for x in scored if x[0][0] == 0], key=lambda x: pref(x[1]))
    selected = [q for _, q in targeted][:n]
    n_targeted = len(selected)
    if len(selected) < n:
        selected += [q for _, q in others][: n - len(selected)]
    return selected, n_targeted
