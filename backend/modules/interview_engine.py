"""
Interview engine: question selection, answer evaluation, session summary.

Interface (exactly what app.py uses):
    get_available_roles()                                  -> list[str]
    get_questions(role, category, n, difficulty="all")     -> list[dict]
    evaluate_answer(question, answer, speech=None)         -> dict
    summarize_session(evaluations)                         -> dict

A question dict has: id, role, type ("technical"|"behavioral"), difficulty, question,
model_answer, keywords.

An evaluation dict has: question, question_id, overall_score, relevance_score,
keyword_coverage, confidence_score, clarity_score, matched_keywords, missed_keywords, feedback.

Scoring (every number is explainable):
    relevance    TF-IDF cosine similarity between the answer and the model answer
    coverage     share of expected concepts mentioned (word-boundary matched)
    confidence   starts at 70; filler words and hedging subtract, concrete examples and
                 adequate length add
    clarity      Flesch reading ease + sentence-length check
    communication  (voice answers only) pace, pauses and volume measured from the recording
                 (modules/speech_analysis.py); when present it carries 10% of the overall score
    overall      35% relevance + 25% coverage + 20% confidence + 20% clarity, where the
                 confidence/clarity share is scaled down when the answer is off-topic
"""

import json
import os
import random
import re
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer

from modules.matcher import keyword_coverage, tfidf_similarity
from modules import speech_analysis, semantic

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUESTION_BANK_PATH = os.path.join(BASE_DIR, "data", "question_bank.json")

WEIGHTS = {"relevance": 0.35, "coverage": 0.25, "confidence": 0.20, "clarity": 0.20}

# TF-IDF cosine similarity between a short free-text answer and a model answer rarely
# exceeds ~0.5 even for an excellent answer, so 0.45 or more counts as full relevance.
RELEVANCE_FULL_MARKS_AT = 0.45

FILLERS = ["um", "umm", "uh", "uhh", "erm", "you know", "i mean", "basically", "literally", "sort of", "kind of"]
HEDGES = [
    "i think",
    "i guess",
    "maybe",
    "probably",
    "not sure",
    "i don't know",
    "i dont know",
    "perhaps",
    "might be",
    "i believe",
    "i suppose",
]
EXAMPLE_MARKERS = [
    "for example",
    "for instance",
    "such as",
    "e.g.",
    "in my project",
    "in my internship",
    "i built",
    "i implemented",
    "i developed",
    "i designed",
    "i used",
    "when i",
]


# ---------------------------------------------------------------------------
# Question bank
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _load_bank():
    with open(QUESTION_BANK_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# Roles that have no questions of their own: they reuse the closest real roles' questions that
# touch the listed skills (plus the behavioral ones), so the practice stays on-topic.
ALIAS_ROLES = {
    "Backend Developer": {
        "from": ["Python Developer", "Java Developer", "Full Stack Developer"],
        "skills": [
            "rest api",
            "sql",
            "mysql",
            "postgresql",
            "mongodb",
            "nosql",
            "dbms",
            "redis",
            "node.js",
            "express",
            "flask",
            "fastapi",
            "spring boot",
            "hibernate",
            "sqlalchemy",
            "system design",
            "microservices",
            "multithreading",
            "design patterns",
        ],
    },
    "Frontend Developer": {"from": ["Full Stack Developer"], "skills": ["html", "css", "javascript", "react", "typescript"]},
    "Data Scientist": {
        "from": ["ML Engineer", "Data Analyst"],
        "skills": [
            "machine learning",
            "statistics",
            "scikit-learn",
            "regression",
            "classification",
            "clustering",
            "feature engineering",
            "model evaluation",
            "pandas",
            "numpy",
            "data analysis",
            "eda",
            "data cleaning",
            "data visualization",
            "deep learning",
        ],
    },
    "AI/NLP Engineer": {
        "from": ["ML Engineer"],
        "skills": [
            "nlp",
            "deep learning",
            "neural networks",
            "transformers",
            "llm",
            "tf-idf",
            "nltk",
            "spacy",
            "tensorflow",
            "pytorch",
            "keras",
            "hugging face",
            "machine learning",
        ],
    },
    "Cloud Engineer": {
        "from": ["DevOps Engineer"],
        "skills": ["aws", "azure", "gcp", "docker", "kubernetes", "linux", "terraform", "infrastructure as code", "monitoring", "ci/cd"],
    },
    "Software Engineer (General)": {
        "from": ["Python Developer", "Java Developer", "Full Stack Developer"],
        "skills": [
            "data structures",
            "algorithms",
            "oop",
            "operating systems",
            "dbms",
            "computer networks",
            "design patterns",
            "system design",
            "multithreading",
            "unit testing",
            "git",
            "java",
            "python",
            "javascript",
        ],
    },
}


def get_real_roles():
    """Roles that have their own questions in the bank."""
    return sorted({q["role"] for q in _load_bank()})


def get_available_roles():
    return sorted(set(get_real_roles()) | set(ALIAS_ROLES))


def role_pool(role):
    """All bank questions usable for `role` (real role or alias role), as copies labelled with `role`."""
    bank = _load_bank()
    if role in ALIAS_ROLES:
        spec = ALIAS_ROLES[role]
        wanted = set(spec["skills"])
        pool = [q for q in bank if q["role"] in spec["from"] and (q["type"] == "behavioral" or wanted & set(q.get("skills", [])))]
        return [dict(q, role=role) for q in pool]
    return [dict(q) for q in bank if q["role"] == role]


def role_source_note(role):
    """Human-readable note on where the questions of an alias role come from ('' for real roles)."""
    if role in ALIAS_ROLES:
        return "Questions for this role are picked from: " + ", ".join(ALIAS_ROLES[role]["from"]) + "."
    return ""


def get_questions(role, category="all", n=3, difficulty="all"):
    """Random selection of up to n questions matching role / type / difficulty."""
    pool = [
        q for q in role_pool(role) if category in (None, "all", q["type"]) and difficulty in (None, "all", q.get("difficulty", "medium"))
    ]
    random.shuffle(pool)
    return pool[: max(0, int(n))]


# ---------------------------------------------------------------------------
# Scoring components
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _bank_vectorizer():
    """TF-IDF fitted on every model answer in the bank so term weights are meaningful."""
    corpus = [q["model_answer"] + " " + " ".join(q.get("keywords", [])) for q in _load_bank()]
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
    vec.fit(corpus)
    return vec


def _relevance(question, answer):
    """TF-IDF relevance; if the optional Sentence-Transformers model is enabled, the final
    relevance is the average of the lexical (TF-IDF) and semantic (embedding) scores."""
    reference = question.get("model_answer", "") + " " + " ".join(question.get("keywords", []) or [])
    sim = tfidf_similarity(answer, reference, vectorizer=_bank_vectorizer())
    lexical = min(100.0, 100.0 * sim / RELEVANCE_FULL_MARKS_AT)
    sem = semantic.semantic_similarity(answer, question.get("model_answer", ""))
    if sem is None:
        return round(lexical, 1)
    semantic_score = min(100.0, 100.0 * max(0.0, sem) / semantic.FULL_MARKS_AT)
    return round((lexical + semantic_score) / 2, 1)


def _count_phrases(text_lower, phrases):
    total, found = 0, []
    for p in phrases:
        n = len(re.findall(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", text_lower))
        if n:
            total += n
            found.append(p)
    return total, found


def _confidence(answer):
    words = re.findall(r"[A-Za-z0-9'+#.\-]+", answer)
    n_words = len(words)
    low = answer.lower()
    filler_n, fillers = _count_phrases(low, FILLERS)
    hedge_n, hedges = _count_phrases(low, HEDGES)
    example_n, _ = _count_phrases(low, EXAMPLE_MARKERS)

    score = 70.0
    score -= min(25.0, 4.0 * filler_n)
    score -= min(25.0, 5.0 * hedge_n)
    if n_words < 15:
        score -= 25
    elif n_words < 30:
        score -= 10
    elif n_words >= 60:
        score += 5
    if example_n:
        score += 15
    return max(0.0, min(100.0, round(score, 1))), fillers, hedges, example_n > 0, n_words


def _flesch(text):
    try:
        import textstat

        return float(textstat.flesch_reading_ease(text))
    except Exception:  # textstat missing: simple syllable-free approximation
        sentences = max(1, len(re.findall(r"[.!?]+", text)) or 1)
        words = max(1, len(text.split()))
        return 206.835 - 1.015 * (words / sentences) - 84.6 * 1.5


def _clarity(answer):
    n_words = len(answer.split())
    if n_words < 8:
        return 20.0, None, 0.0
    ease = _flesch(answer)
    sentences = [s for s in re.split(r"[.!?]+", answer) if s.strip()]
    avg_len = n_words / max(1, len(sentences))
    if 30 <= ease <= 80:
        score = 100.0
    elif ease < 30:
        score = max(40.0, 100.0 - (30 - ease) * 1.5)
    else:
        score = max(60.0, 100.0 - (ease - 80) * 1.0)
    if avg_len > 35:
        score -= min(25.0, (avg_len - 35) * 1.5)
    return round(max(0.0, min(100.0, score)), 1), round(ease, 1), round(avg_len, 1)


# ---------------------------------------------------------------------------
# Public evaluation
# ---------------------------------------------------------------------------
MAX_ANSWER_CHARS = 6000
_SPEECH_KEYS = (
    "duration_s",
    "speaking_s",
    "pause_ratio",
    "pause_count",
    "long_pause_count",
    "longest_pause_s",
    "mean_volume_db",
    "volume_variation_db",
)


def _speech_ok(speech):
    """True when the audio summary has every number communication_report needs."""
    if not isinstance(speech, dict):
        return False
    if speech.get("silent"):
        return True
    try:
        return all(float(speech[k]) == float(speech[k]) for k in _SPEECH_KEYS)
    except (KeyError, TypeError, ValueError):
        return False


_STAR_CUES = {
    "situation": ["situation", "context", "when i", "project"],
    "task": ["task", "goal", "responsib"],
    "action": ["i took", "i decided", "i built", "i implemented", "i created", "action", "i did", "i worked"],
    "result": ["result", "outcome", "improved", "reduced", "increased", "achieved", "learned"],
}


def _empty_result(question, base):
    base.update(
        {
            "overall_score": 0.0,
            "relevance_score": 0.0,
            "keyword_coverage": 0.0,
            "confidence_score": 0.0,
            "clarity_score": 0.0,
            "matched_keywords": [],
            "missed_keywords": list(question.get("keywords", []) or []),
            "feedback": [
                "No answer was provided. Even a short attempt earns partial credit — try to state the core idea, then add an example."
            ],
        }
    )
    return base


def _overall_score(relevance, coverage, confidence, clarity):
    """Delivery counts only as much as the answer is on-topic, so fluent but irrelevant cannot score well."""
    gate = min(1.0, 0.3 + relevance / 50.0)
    return (
        WEIGHTS["relevance"] * relevance
        + WEIGHTS["coverage"] * coverage
        + gate * (WEIGHTS["confidence"] * confidence + WEIGHTS["clarity"] * clarity)
    )


def _content_feedback(relevance, matched, missed):
    out = []
    if relevance < 40:
        out.append(
            "Your answer drifts from what the question asks. Start by directly defining or answering the core question, then expand."
        )
    elif relevance >= 75:
        out.append("Strong, on-topic answer that closely follows the expected explanation.")
    if missed:
        out.append("Try to include these key concepts: " + ", ".join(missed[:5]) + ".")
    elif matched:
        out.append("You covered every key concept the question looks for.")
    return out


def _delivery_feedback(n_words, fillers, hedges, has_example, ease, avg_len):
    out = []
    if n_words < 30:
        out.append(f"Your answer is short ({n_words} words). Aim for 40-120 words with a clear structure.")
    if fillers:
        out.append("Reduce filler words (" + ", ".join(fillers[:3]) + ") — they weaken how confident you sound.")
    if hedges:
        out.append("Avoid hedging phrases (" + ", ".join(hedges[:3]) + "). State what you know directly.")
    if not has_example:
        out.append("Add a concrete example or project experience (e.g. 'In my project I used…').")
    if ease is not None and ease < 30:
        out.append("Your sentences are dense and hard to read. Use shorter sentences.")
    if avg_len and avg_len > 35:
        out.append("Break long sentences into shorter ones for clarity.")
    return out


def _star_feedback(answer):
    low = answer.lower()
    absent = [part for part, cues in _STAR_CUES.items() if not any(c in low for c in cues)]
    return ["Structure with STAR — your answer is missing: " + ", ".join(absent) + "."] if absent else []


def _speech_fields(comm):
    """The voice-delivery numbers that are stored with an answer."""
    fields = {k: comm[k] for k in ("duration_s", "wpm", "pace_label", "pause_count", "longest_pause_s", "pause_ratio", "mean_volume_db")}
    fields.update({k: comm[k] for k in ("pitch_mean_hz", "pitch_variation_st", "tone_label") if k in comm})
    return fields


def _add_insights(result, answer, behavioral):
    from modules.nlp_insights import answer_insights
    from modules.quality_model import predict_quality

    insights = answer_insights(answer, behavioral=behavioral)
    result["insights"] = insights
    result["feedback"] = result["feedback"] + insights["tips"]
    ml = predict_quality(result)
    if ml:
        result["ml_quality"] = ml


def evaluate_answer(question, answer, speech=None):
    """`speech` (optional) is the dict returned by speech_analysis.analyze_audio for a voice answer."""
    answer = (answer or "").replace("\x00", " ").strip()[:MAX_ANSWER_CHARS]
    if not _speech_ok(speech):
        speech = None  # ignore a broken audio summary instead of crashing
    base = {"question": question["question"], "question_id": question.get("id")}
    if not answer:
        return _empty_result(question, base)

    behavioral = question.get("type") == "behavioral"
    relevance = _relevance(question, answer)
    coverage, matched, missed = keyword_coverage(answer, question.get("keywords", []))
    confidence, fillers, hedges, has_example, n_words = _confidence(answer)
    clarity, ease, avg_len = _clarity(answer)
    overall = _overall_score(relevance, coverage, confidence, clarity)

    feedback = _content_feedback(relevance, matched, missed)
    feedback += _delivery_feedback(n_words, fillers, hedges, has_example, ease, avg_len)
    if behavioral:
        feedback += _star_feedback(answer)
    if not feedback:
        feedback.append("Good answer. Keep practising to stay consistent.")

    comm = speech_analysis.communication_report(speech, n_words) if speech else None
    if comm:
        overall = 0.9 * overall + 0.1 * comm["communication_score"]
        feedback.extend(comm["feedback"])

    base.update(
        {
            "overall_score": round(overall, 1),
            "relevance_score": relevance,
            "keyword_coverage": coverage,
            "confidence_score": confidence,
            "clarity_score": clarity,
            "matched_keywords": matched,
            "missed_keywords": missed,
            "feedback": feedback,
        }
    )
    if comm:
        base["communication_score"] = comm["communication_score"]
        base["speech"] = _speech_fields(comm)
    _add_insights(base, answer, behavioral)
    return base


def summarize_session(evaluations):
    if not evaluations:
        return {
            "avg_overall_score": 0.0,
            "avg_relevance": 0.0,
            "avg_keyword_coverage": 0.0,
            "avg_confidence": 0.0,
            "avg_clarity": 0.0,
            "strongest_question": "—",
            "strongest_score": 0.0,
            "weakest_question": "—",
            "weakest_score": 0.0,
        }

    def avg(key):
        return round(sum(e[key] for e in evaluations) / len(evaluations), 1)

    best = max(evaluations, key=lambda e: e["overall_score"])
    worst = min(evaluations, key=lambda e: e["overall_score"])
    voice = [e["communication_score"] for e in evaluations if "communication_score" in e]
    extra = {"avg_communication": round(sum(voice) / len(voice), 1), "voice_answers": len(voice)} if voice else {}
    return {
        **extra,
        "avg_overall_score": avg("overall_score"),
        "avg_relevance": avg("relevance_score"),
        "avg_keyword_coverage": avg("keyword_coverage"),
        "avg_confidence": avg("confidence_score"),
        "avg_clarity": avg("clarity_score"),
        "strongest_question": best["question"],
        "strongest_score": best["overall_score"],
        "weakest_question": worst["question"],
        "weakest_score": worst["overall_score"],
    }
