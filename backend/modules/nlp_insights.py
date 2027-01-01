"""Extra NLP feedback for an answer: emotional tone (sentiment), coherence, filler words, and for behavioral
answers the STAR structure and emotional-intelligence cues.

    answer_insights(text, behavioral=False) -> {"sentiment", "coherence", "fillers", "words", "tips", ...}

Everything is rule based and offline (small word lists + overlap between the answer's own sentences), so every
result can be explained in a viva. These are practice hints, not a psychological test: the word lists are short
and sarcasm or negation tricks can fool them.
"""

import re

import numpy as np

POSITIVE = {
    "improved",
    "improve",
    "success",
    "successful",
    "successfully",
    "achieved",
    "achievement",
    "learned",
    "learn",
    "enjoy",
    "enjoyed",
    "excited",
    "passionate",
    "confident",
    "strong",
    "best",
    "better",
    "great",
    "good",
    "helped",
    "solved",
    "built",
    "delivered",
    "completed",
    "collaborated",
    "opportunity",
    "growth",
    "efficient",
    "effective",
    "reliable",
    "clear",
    "proud",
    "motivated",
    "happy",
    "positive",
    "easy",
    "useful",
    "benefit",
}
NEGATIVE = {
    "fail",
    "failed",
    "failure",
    "problem",
    "difficult",
    "hard",
    "struggled",
    "confused",
    "worried",
    "nervous",
    "afraid",
    "bad",
    "worst",
    "weak",
    "boring",
    "hate",
    "stress",
    "stressed",
    "panic",
    "mistake",
    "wrong",
    "unable",
    "cannot",
    "can't",
    "never",
    "impossible",
    "late",
    "slow",
    "poor",
    "lazy",
    "angry",
}
NEGATORS = {"not", "no", "never", "n't", "without"}
INTENSE_NEGATIVE = {"hate", "worst", "panic", "afraid", "angry", "impossible"}
FILLERS = ["um", "umm", "uh", "uhh", "erm", "like", "you know", "i mean", "basically", "actually", "literally", "sort of", "kind of"]
CONNECTORS = {
    "because",
    "therefore",
    "however",
    "so",
    "then",
    "first",
    "second",
    "finally",
    "also",
    "for example",
    "for instance",
    "as a result",
    "in addition",
    "although",
    "while",
    "since",
    "which",
    "thus",
    "hence",
    "next",
}
STAR_CUES = {
    "situation": ["situation", "when i", "during", "once", "at that time", "our team", "in my project", "in my internship", "in college"],
    "task": ["task", "responsible", "my role", "my goal", "objective", "needed to", "had to", "my job", "i was asked"],
    "action": [
        "i decided",
        "i built",
        "i implemented",
        "i created",
        "i organized",
        "i organised",
        "i started",
        "i took",
        "i suggested",
        "i planned",
        "i worked",
        "i used",
        "i listened",
        "i divided",
        "i wrote",
        "i tested",
        "i took action",
    ],
    "result": [
        "result",
        "as a result",
        "outcome",
        "finally",
        "achieved",
        "improved",
        "reduced",
        "increased",
        "delivered",
        "completed",
        "successful",
        "we won",
        "learned",
        "on time",
    ],
}
EI_CUES = {
    "self_awareness": ["i learned", "mistake", "realized", "realised", "i improved", "feedback", "reflect", "my weakness", "i understood"],
    "empathy": ["listened", "understood", "helped", "supported", "their perspective", "felt", "respect", "encouraged", "patient"],
    "teamwork": [" we ", "team", "together", "collaborat", "shared", "divided the work"],
}


def _words(text):
    return re.findall(r"[a-z']+", (text or "").lower())


def _sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", (text or "").strip())
    return [p.strip() for p in parts if len(_words(p)) >= 3]


def sentiment(text):
    """Lexicon score from -1 (negative) to +1 (positive) plus a label for an interview answer."""
    words = _words(text)
    if not words:
        return {"label": "neutral", "score": 0.0, "positive_words": 0, "negative_words": 0}
    pos = neg = 0
    for i, w in enumerate(words):
        negated = i > 0 and words[i - 1] in NEGATORS
        if w in POSITIVE:
            if negated:
                neg += 1
            else:
                pos += 1
        elif w in NEGATIVE:
            if negated:
                pos += 1
            else:
                neg += 2 if w in INTENSE_NEGATIVE else 1
    total = pos + neg
    score = 0.0 if total == 0 else round((pos - neg) / total, 2)
    # a short answer with a few emotional words should not look extreme
    score = round(score * min(1.0, total / 4.0), 2)
    label = "positive" if score >= 0.25 else "negative" if score <= -0.25 else "neutral"
    return {"label": label, "score": score, "positive_words": pos, "negative_words": neg}


def coherence(text):
    """0-100: do the sentences follow each other? Uses overlap of content words between neighbouring
    sentences plus linking words (because, however, first, finally ...)."""
    sentences = _sentences(text)
    n_words = len(_words(text))
    if len(sentences) < 2:
        return {"score": 50.0 if n_words >= 8 else 0.0, "label": "too short to judge", "sentences": len(sentences), "connectors": 0}
    stop = set(
        "a an the and or of to in on for with is are was were be been it this that as at by from i we you they he she my our your their".split()
    )
    sets = [{w for w in _words(s) if w not in stop and len(w) > 2} for s in sentences]
    overlaps = []
    for a, b in zip(sets, sets[1:]):
        if a and b:
            overlaps.append(len(a & b) / min(len(a), len(b)))
    overlap = float(np.mean(overlaps)) if overlaps else 0.0
    low = " " + " ".join(_words(text)) + " "
    found = sorted({c for c in CONNECTORS if f" {c} " in low})
    link = min(1.0, len(found) / max(1.0, len(sentences) / 2))
    score = round(100 * min(1.0, 0.45 * min(1.0, overlap / 0.25) + 0.55 * link), 1)
    label = "well connected" if score >= 65 else "some jumps between ideas" if score >= 35 else "ideas feel disconnected"
    return {"score": score, "label": label, "sentences": len(sentences), "connectors": len(found)}


def fillers(text):
    low = " " + " ".join(_words(text)) + " "
    counts = {}
    for f in FILLERS:
        c = low.count(f" {f} ")
        if c:
            counts[f] = c
    total = sum(counts.values())
    n = max(1, len(_words(text)))
    per_100 = round(100 * total / n, 1)
    return {"total": total, "per_100_words": per_100, "found": dict(sorted(counts.items(), key=lambda kv: -kv[1])[:5])}


def star_analysis(text):
    """Which parts of the STAR format (Situation, Task, Action, Result) does a behavioral answer contain?"""
    low = " " + " ".join(_words(text)) + " "
    present = {part: any(f" {cue.strip()}" in low or cue in low for cue in cues) for part, cues in STAR_CUES.items()}
    covered = sum(present.values())
    missing = [p.title() for p, ok in present.items() if not ok]
    label = "complete STAR structure" if covered == 4 else "partly structured" if covered >= 2 else "no clear structure"
    return {"present": present, "covered": covered, "label": label, "missing": missing}


def emotional_intelligence(text):
    """Counts of self-awareness, empathy and teamwork cues in a behavioral answer."""
    low = " " + " ".join(_words(text)) + " "
    counts = {k: sum(1 for cue in cues if cue in low) for k, cues in EI_CUES.items()}
    return {"counts": counts, "total": sum(counts.values())}


def answer_insights(text, behavioral=False):
    words = len(_words(text))
    out = {"words": words, "sentiment": sentiment(text), "coherence": coherence(text), "fillers": fillers(text)}
    tips = []
    if words >= 15:
        if out["sentiment"]["label"] == "negative":
            tips.append("The tone of your answer sounds negative. Describe challenges, then focus on what you did and what you learned.")
        if out["coherence"]["score"] < 35 and out["coherence"]["sentences"] >= 2:
            tips.append("Your ideas feel disconnected. Link them with words like 'because', 'for example' and 'as a result'.")
        if out["fillers"]["per_100_words"] >= 4:
            tips.append("Many filler words (" + ", ".join(out["fillers"]["found"]) + "). Pause silently instead.")
    if behavioral:
        out["star"] = star_analysis(text)
        out["emotional_intelligence"] = emotional_intelligence(text)
        if words >= 15:
            if out["star"]["missing"]:
                tips.append("Structure it as STAR. Missing: " + ", ".join(out["star"]["missing"]) + ".")
            ei = out["emotional_intelligence"]["counts"]
            if ei["self_awareness"] == 0:
                tips.append("Show self-awareness: say what you learned or what you would do differently.")
            if ei["empathy"] == 0 and ei["teamwork"] == 0:
                tips.append("Mention the people involved: how you listened to, supported or worked with others.")
    out["tips"] = tips
    return out
