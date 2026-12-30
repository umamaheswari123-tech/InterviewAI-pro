"""Check the answer scorer against HUMAN ratings.      python backend/tools/validation/scorer_validation.py make   -> rating sheet
                                                        python backend/tools/validation/scorer_validation.py report <filled.csv>
Why: the scorer's numbers are only meaningful if they agree with what people think of an answer.

Steps (about 1 hour with 3 teammates):
 1. `make` writes validation_sheet.csv with 60 interview questions and an empty `answer` column.
 2. Teammates type answers: some good, some average, some poor, some off-topic (a spread matters).
 3. Two other people rate every answer from 1 (very poor) to 5 (excellent) in rater1 / rater2, without seeing the scorer's output.
 4. `report` computes: agreement between the two raters, and the rank correlation (Spearman) between the human average and the scorer.
It reports what it finds, good or bad. With few answers the result is only a rough indication."""
import csv
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1          # tied values share the average rank
        i = j + 1
    return r


def pearson(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va, vb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    return cov / (va * vb) ** 0.5 if va and vb else float("nan")


def spearman(a, b):
    return pearson(ranks(a), ranks(b))


def make(path="validation_sheet.csv", n=60):
    from modules.interview_engine import _load_bank
    bank = [q for q in _load_bank() if q["type"] == "technical"]
    random.seed(7)
    qs = random.sample(bank, min(n, len(bank)))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["question_id", "question", "answer", "rater1", "rater2"])
        for q in qs:
            w.writerow([q["id"], q["question"], "", "", ""])
    print(f"Wrote {path} with {len(qs)} questions. Fill 'answer' (spread of quality), then raters fill rater1/rater2 (1-5).")


def report(path):
    from modules.interview_engine import _load_bank, evaluate_answer
    bank = {q["id"]: q for q in _load_bank()}
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                a, b = float(r["rater1"]), float(r["rater2"])
            except (ValueError, KeyError):
                continue
            if r["answer"].strip() and r["question_id"] in bank and 1 <= a <= 5 and 1 <= b <= 5:
                rows.append((r["question_id"], r["answer"], a, b))
    if len(rows) < 20:
        sys.exit(f"Only {len(rows)} complete rows. Use at least 20 (50+ is better).")
    human = [(a + b) / 2 for _, _, a, b in rows]
    machine = [evaluate_answer(bank[q], ans)["overall_score"] for q, ans, _, _ in rows]
    inter = spearman([r[2] for r in rows], [r[3] for r in rows])
    rho = spearman(human, machine)
    mae = sum(abs(h * 20 - m) for h, m in zip(human, machine)) / len(rows)
    print(f"Rated answers: {len(rows)}")
    print(f"Agreement between the two human raters (Spearman): {inter:.2f}")
    print(f"Scorer vs human average (Spearman):                {rho:.2f}")
    print(f"Mean gap when human 1-5 is mapped to 0-100:         {mae:.1f} points")
    if inter < 0.5:
        print("Note: the raters disagree a lot, so the comparison is unreliable. Agree on a rating guide and rate again.")
    print("Reading it: 0.7+ strong, 0.5-0.7 moderate, below 0.5 weak. Report the number honestly, with the sample size.")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "make":
        make()
    elif len(sys.argv) >= 3 and sys.argv[1] == "report":
        report(sys.argv[2])
    else:
        print(__doc__)
