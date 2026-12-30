"""
Matching & similarity utilities (all offline, scikit-learn TF-IDF).

    tfidf_similarity(a, b)                 -> float in [0, 1]
    keyword_coverage(answer, keywords)     -> (coverage_percent, matched, missed)
    resume_jd_match(resume_text, jd_text, resume_skills, jd_skills) -> dict
"""

import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

SKILL_WEIGHT = 0.8   # match score = 80% skill overlap
TEXT_WEIGHT = 0.2    #             + 20% calibrated TF-IDF text similarity
# A whole resume compared with a short job description almost never reaches a cosine similarity above
# about 0.20-0.30, even for a perfect candidate. Used raw, that capped scores around 35-60%. So the cosine is
# calibrated: 0.20 or more counts as a full text match (the same idea as RELEVANCE_FULL_MARKS_AT for answers).
TFIDF_FULL_MARKS_AT = 0.20


def tfidf_similarity(text_a, text_b, vectorizer=None):
    """Cosine similarity of the TF-IDF vectors of two texts (0.0 - 1.0)."""
    if not (text_a or "").strip() or not (text_b or "").strip():
        return 0.0
    try:
        if vectorizer is None:
            vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
            matrix = vectorizer.fit_transform([text_a, text_b])
        else:
            matrix = vectorizer.transform([text_a, text_b])
        return float(cosine_similarity(matrix[0], matrix[1])[0][0])
    except ValueError:  # empty vocabulary (e.g. only stop words)
        return 0.0


def _keyword_pattern(keyword):
    """Word-boundary regex; tolerates plurals and hyphen/space variants (cpu-bound == cpu bound)."""
    parts = [re.escape(p) for p in re.split(r"[\s\-]+", keyword.strip().lower()) if p]
    body = r"[\s\-]*".join(parts)
    return re.compile(r"(?<![a-z0-9])" + body + r"(?:s|es)?(?![a-z0-9])", re.I)


def keyword_coverage(answer, keywords):
    """Share of expected concepts mentioned in the answer. Returns (percent, matched, missed)."""
    keywords = [k for k in (keywords or []) if str(k).strip()]
    if not keywords:
        return 0.0, [], []
    matched, missed = [], []
    for kw in keywords:
        (matched if _keyword_pattern(str(kw)).search(answer or "") else missed).append(kw)
    return round(100 * len(matched) / len(keywords), 1), matched, missed


def resume_jd_match(resume_text, jd_text, resume_skills, jd_skills):
    """Blend explicit skill overlap (80%) with calibrated TF-IDF text similarity (20%)."""
    resume_set, jd_set = set(resume_skills), set(jd_skills)
    matched = [s for s in jd_skills if s in resume_set]
    missing = [s for s in jd_skills if s not in resume_set]
    extra = [s for s in resume_skills if s not in jd_set]

    cosine = tfidf_similarity(resume_text, jd_text)
    tfidf_score = round(100 * cosine, 1)                                  # raw cosine similarity
    text_match = round(min(100.0, 100 * cosine / TFIDF_FULL_MARKS_AT), 1)  # calibrated 0-100
    warning = None
    if jd_skills:
        skill_overlap = round(100 * len(matched) / len(jd_skills), 1)
        final = round(SKILL_WEIGHT * skill_overlap + TEXT_WEIGHT * text_match, 1)
    else:
        skill_overlap = 0.0
        final = text_match
        warning = ("No recognisable skills were found in the job description, so the score "
                   "uses text similarity only. Paste a fuller job description for a better result.")

    return {
        "final_score": min(final, 100.0),
        "skill_overlap_score": skill_overlap,
        "tfidf_score": tfidf_score,
        "text_match_score": text_match,
        "matched_skills": matched,
        "missing_skills": missing,
        "extra_skills": extra,
        "warning": warning,
    }
