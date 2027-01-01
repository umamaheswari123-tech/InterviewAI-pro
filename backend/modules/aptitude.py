"""
Aptitude round (v5): quantitative, logical reasoning, verbal ability.
Questions live in data/aptitude_bank.json and are graded automatically.
"""

import json
import os
import random

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANK_PATH = os.path.join(BASE_DIR, "data", "aptitude_bank.json")

CATEGORY_LABELS = {
    "quantitative": "Quantitative Aptitude",
    "logical": "Logical Reasoning",
    "verbal": "Verbal Ability",
}


def load_bank():
    with open(BANK_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_categories():
    return list(CATEGORY_LABELS.keys())


def get_aptitude_questions(category="all", n=10, rng=None):
    rng = rng or random
    bank = load_bank()
    if category != "all":
        bank = [q for q in bank if q["category"] == category]
    rng.shuffle(bank)
    return bank[: min(n, len(bank))]


def grade(questions, chosen):
    """chosen: {question_id: selected_option_index or None}.
    Returns {"score", "total", "percent", "by_category", "details"}."""
    score, by_cat, details = 0, {}, []
    for q in questions:
        pick = chosen.get(q["id"])
        correct = pick == q["answer_index"]
        score += int(correct)
        c = by_cat.setdefault(q["category"], {"score": 0, "total": 0})
        c["total"] += 1
        c["score"] += int(correct)
        details.append(
            {
                "id": q["id"],
                "category": q["category"],
                "question": q["question"],
                "options": q["options"],
                "your_answer": pick,
                "correct_answer": q["answer_index"],
                "correct": correct,
                "explanation": q["explanation"],
            }
        )
    total = len(questions)
    return {
        "score": score,
        "total": total,
        "percent": round(100 * score / total, 1) if total else 0.0,
        "by_category": by_cat,
        "details": details,
    }
