"""Supervised answer-quality model (logistic regression), used next to the rule-based score.

    quality_features(evaluation)  -> the numbers the model looks at
    predict_quality(evaluation)   -> {"probability": 0-100, "label": "strong" | "weak"} or None if no model file

The model is trained by tools/train_quality_model.py and stored as plain JSON (coefficients only, no pickle),
so it is safe to ship and easy to explain. It does not change the overall score; it is shown as a second opinion.

Honest scope: the training labels are built from our own question bank (full model answers = strong;
off-topic, too short, vague and hedged answers = weak), so this is weak supervision. Its cross-validated
accuracy measures how well it separates those cases, not how a human interviewer would grade real answers.
To make it learn from more data, add questions in the admin panel and run the training tool again.
"""

import json
import math
import os

MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "quality_model.json")
FEATURES = ["relevance", "keyword_coverage", "confidence", "clarity", "log_words", "coherence", "fillers_per_100", "sentiment"]
_MODEL = None


def quality_features(ev):
    ins = ev.get("insights") or {}
    words = ins.get("words", 0)
    return [
        float(ev.get("relevance_score", 0)) / 100.0,
        float(ev.get("keyword_coverage", 0)) / 100.0,
        float(ev.get("confidence_score", 0)) / 100.0,
        float(ev.get("clarity_score", 0)) / 100.0,
        math.log1p(words) / math.log1p(200),
        float((ins.get("coherence") or {}).get("score", 0)) / 100.0,
        min(float((ins.get("fillers") or {}).get("per_100_words", 0)), 20.0) / 20.0,
        float((ins.get("sentiment") or {}).get("score", 0)),
    ]


def load_model(path=None):
    global _MODEL
    path = path or MODEL_PATH
    try:
        with open(path, encoding="utf-8") as f:
            model = json.load(f)
        if model.get("features") != FEATURES:
            return None
    except (OSError, ValueError):
        return None
    if path == MODEL_PATH:
        _MODEL = model
    return model


def predict_quality(ev, model=None):
    model = model or _MODEL or load_model()
    if not model:
        return None
    x = quality_features(ev)
    z = model["intercept"] + sum(((v - m) / s) * w for v, m, s, w in zip(x, model["mean"], model["scale"], model["coef"]))
    p = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))
    return {"probability": round(100 * p, 1), "label": "strong" if p >= 0.5 else "weak"}
