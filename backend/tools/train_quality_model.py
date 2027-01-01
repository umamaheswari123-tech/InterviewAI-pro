"""Train the answer-quality model and write data/quality_model.json.

    python backend/tools/train_quality_model.py            (from the project folder)

Training data (weak supervision): for every question in the bank, including questions added by admins
    strong (label 1): the full model answer, and the model answer with one sentence removed
    weak   (label 0): an answer to another question, the first few words only, a vague generic answer with one
                      keyword, a hedging answer, "I do not know"
Evaluation: 5-fold cross-validation grouped by question, so no question appears in both training and test.
The near-perfect scores only show that these cases are easy to tell apart; they are not the accuracy of grading
real student answers (that would need answers graded by human interviewers).
"""

import json
import os
import random
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("DATABASE_URL", "sqlite:///" + os.path.join(tempfile.mkdtemp(), "train.db"))

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

from modules import db, interview_engine as ie, quality_model as qm

VAGUE = [
    "It depends on the situation. I would try to do my best, think about it carefully and learn more about it.",
    "This is an important topic and many people use it in different ways in the industry.",
    "I have worked with this a little and I think it is useful in many cases.",
]
HEDGE = "I think maybe it could be something like that, but I am not really sure, probably it is related to {a} and perhaps {b}."


def sentences(text):
    return [s.strip() for s in text.replace("?", ".").split(".") if s.strip()]


def build_samples(bank, seed=7):
    rng = random.Random(seed)
    rows = []  # (question, answer, label)
    for q in bank:
        model = q["model_answer"]
        sents = sentences(model)
        rows.append((q, model, 1))
        if len(sents) >= 3:
            drop = rng.randrange(1, len(sents))
            rows.append((q, ". ".join(s for i, s in enumerate(sents) if i != drop) + ".", 1))
        others = [o for o in bank if o["id"] != q["id"] and o["role"] != q["role"]] or [o for o in bank if o["id"] != q["id"]]
        for o in rng.sample(others, min(2, len(others))):
            rows.append((q, o["model_answer"], 0))
        rows.append((q, " ".join(model.split()[:8]), 0))
        kws = q["keywords"] or ["it"]
        rows.append((q, rng.choice(VAGUE) + " " + rng.choice(kws) + ".", 0))
        rows.append((q, HEDGE.format(a=rng.choice(kws), b=rng.choice(kws)), 0))
        rows.append((q, "I do not know.", 0))
    return rows


def main(out_path=None, quiet=False):
    db.init_db()
    bank = list(ie._load_bank())
    try:
        bank += db.get_custom_questions(None, "all", "all")  # questions added in the admin panel
    except Exception:
        pass
    seen, uniq = set(), []
    for q in bank:
        if q["id"] not in seen and q.get("model_answer") and q.get("keywords"):
            seen.add(q["id"])
            uniq.append(q)
    rows = build_samples(uniq)
    X, y, groups = [], [], []
    for q, ans, label in rows:
        ev = ie.evaluate_answer(q, ans)
        X.append(qm.quality_features(ev))
        y.append(label)
        groups.append(q["id"])
    X, y, groups = np.array(X), np.array(y), np.array(groups)

    preds, probs, truth = [], [], []
    for tr, te in GroupKFold(n_splits=5).split(X, y, groups):
        sc = StandardScaler().fit(X[tr])
        clf = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000).fit(sc.transform(X[tr]), y[tr])
        p = clf.predict_proba(sc.transform(X[te]))[:, 1]
        probs.extend(p)
        preds.extend((p >= 0.5).astype(int))
        truth.extend(y[te])
    metrics = {
        "samples": int(len(y)),
        "questions": int(len(uniq)),
        "positive_share": round(float(y.mean()), 3),
        "cv_accuracy": round(accuracy_score(truth, preds), 4),
        "cv_precision": round(precision_score(truth, preds), 4),
        "cv_recall": round(recall_score(truth, preds), 4),
        "cv_f1": round(f1_score(truth, preds), 4),
        "cv_roc_auc": round(roc_auc_score(truth, probs), 4),
        "folds": "5-fold, grouped by question",
    }
    sc = StandardScaler().fit(X)
    clf = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000).fit(sc.transform(X), y)
    model = {
        "features": qm.FEATURES,
        "mean": [float(v) for v in sc.mean_],
        "scale": [float(v) if v else 1.0 for v in sc.scale_],
        "coef": [float(v) for v in clf.coef_[0]],
        "intercept": float(clf.intercept_[0]),
        "metrics": metrics,
        "trained_at": time.strftime("%Y-%m-%d"),
        "note": "Weak supervision from the question bank; see modules/quality_model.py for what this does and does not show.",
    }
    out_path = out_path or qm.MODEL_PATH
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(model, f, indent=2)
    if not quiet:
        print("Saved", out_path)
        for k, v in metrics.items():
            print(f"  {k}: {v}")
        print("  coefficients:", dict(zip(qm.FEATURES, [round(c, 2) for c in model["coef"]])))
    return model


if __name__ == "__main__":
    main()
