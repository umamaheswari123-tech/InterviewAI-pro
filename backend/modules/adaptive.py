"""Real-time adaptive difficulty and a personal learning path.

How it works (simple enough to explain in a viva):
  * The candidate has an ability value `theta` between -2 and +2 (0 = average).
  * Each question has a difficulty: easy = -1, medium = 0, hard = +1.
  * After every answer, theta moves toward the result, like an Elo / item-response rating:
        expected = 1 / (1 + exp(-1.7 * (theta - difficulty)))     # chance of a good answer
        theta   += K * (score/100 - expected)                     # K depends on the chosen learning pace
    A strong answer to a hard question raises theta a lot; a weak answer to an easy one lowers it.
  * The next question is the unused one whose difficulty is closest to theta, with a small bonus
    for the skills the candidate just missed. When the candidate is doing very well on technical
    questions a behavioral question is mixed in, as the base paper describes.

    adaptive_step(...)  -> next question, ability level and the reason.
    learning_path(...)  -> level, trend, habits, weak areas and next steps from past sessions.
"""

import math
import random

DIFFICULTY_B = {"easy": -1.0, "medium": 0.0, "hard": 1.0}
PACE_K = {"gentle": 0.4, "standard": 0.6, "fast": 0.85}  # how quickly the level moves after each answer
THETA_MIN, THETA_MAX = -2.0, 2.0


def _expected(theta, b):
    return 1.0 / (1.0 + math.exp(-1.7 * (theta - b)))


def update_ability(theta, difficulty, score, k=0.6):
    b = DIFFICULTY_B.get(difficulty, 0.0)
    theta = theta + k * (float(score) / 100.0 - _expected(theta, b))
    return max(THETA_MIN, min(THETA_MAX, theta))


def level_name(theta):
    if theta < -0.6:
        return "Beginner"
    if theta < 0.4:
        return "Intermediate"
    return "Advanced"


def target_difficulty(theta):
    return "easy" if theta < -0.5 else "hard" if theta > 0.5 else "medium"


def start_theta(level=None, past_average=None):
    """Starting ability: from the average score of earlier sessions if any, else from the resume level."""
    if past_average is not None:
        return max(THETA_MIN, min(THETA_MAX, (float(past_average) - 60.0) / 25.0))
    return {"fresher": -0.3, "experienced": 0.5}.get(level or "", 0.0)


def choose_next(pool, asked_ids, theta, weak_skills=None, history=None, rng=None, weights=None):
    """Pick the next question from `pool` (a list of question dicts)."""
    rng = rng or random
    weak = {s.lower() for s in (weak_skills or [])}
    candidates = [q for q in pool if q["id"] not in set(asked_ids)]
    if not candidates:
        return None, "no more questions are available for this role"
    history = history or []
    recent_types = [h["type"] for h in history[-3:]]
    last = history[-1] if history else None
    want_behavioral = last is not None and last["type"] == "technical" and last["score"] >= 75 and "behavioral" not in recent_types
    typed = [q for q in candidates if q.get("type") == "behavioral"] if want_behavioral else []
    pool2 = typed or candidates

    def rank(q):
        gap = abs(DIFFICULTY_B.get(q.get("difficulty", "medium"), 0.0) - theta)
        skill_bonus = 0.35 * len(weak & {str(s).lower() for s in (q.get("skills") or [])})
        focus_bonus = 0.0
        if weights:
            tags = {str(s).lower() for s in (q.get("skills") or [])}
            focus_bonus = 0.15 * sum(w for s, w in weights.items() if s in tags)
        return -gap + skill_bonus + focus_bonus + rng.random() * 0.05

    best = max(pool2, key=rank)
    if want_behavioral and typed:
        reason = "You are doing well on technical questions, so a behavioral question tests a different skill."
    elif last is None:
        reason = f"First question: {best.get('difficulty', 'medium')} level, matched to your starting level."
    else:
        d = best.get("difficulty", "medium")
        if last["score"] >= 75:
            reason = f"Your last answer scored {last['score']}%, so the next question is {d}."
        elif last["score"] < 45:
            reason = f"Your last answer scored {last['score']}%, so the next question is {d} to rebuild confidence."
        else:
            reason = f"Your last answer scored {last['score']}%, so the next question stays around {d} level."
    return best, reason


def public_question(q):
    return {"id": q["id"], "role": q.get("role"), "type": q.get("type"), "difficulty": q.get("difficulty"), "question": q["question"]}


def adaptive_step(pool, answers, total, evaluate, find_question, theta0=0.0, weights=None, rng=None, pace="standard"):
    """Evaluate the answers given so far and choose the next question.

    pool:          question dicts of the chosen role
    answers:       [{"id", "answer", "speech"?}] in the order they were asked
    evaluate:      function(question, answer, speech) -> evaluation dict (interview_engine.evaluate_answer)
    find_question: function(id) -> question dict or None
    pace:          "gentle", "standard" or "fast": how quickly the level reacts to each answer
    """
    k = PACE_K.get(pace, PACE_K["standard"])
    theta = theta0
    history, evaluations, trail = [], [], []
    for a in answers:
        q = find_question(a["id"])
        if q is None:
            raise KeyError(f"Unknown question id: {a['id']}")
        ev = evaluate(q, a.get("answer", ""), a.get("speech"))
        evaluations.append(ev)
        theta = update_ability(theta, q.get("difficulty", "medium"), ev["overall_score"], k)
        history.append(
            {
                "id": q["id"],
                "type": q.get("type", "technical"),
                "difficulty": q.get("difficulty", "medium"),
                "score": ev["overall_score"],
                "missed": ev.get("missed_keywords", []),
            }
        )
        trail.append(
            {"id": q["id"], "difficulty": q.get("difficulty", "medium"), "score": ev["overall_score"], "theta_after": round(theta, 2)}
        )
    finished = len(answers) >= total
    nxt, reason = (
        (None, "Interview complete.")
        if finished
        else choose_next(
            pool,
            [a["id"] for a in answers],
            theta,
            weak_skills=[w for h in history[-2:] for w in h["missed"]],
            history=history,
            rng=rng,
            weights=weights,
        )
    )
    if nxt is None and not finished:
        finished = True
    return {
        "finished": finished,
        "theta": round(theta, 2),
        "level": level_name(theta),
        "next_difficulty": target_difficulty(theta),
        "trail": trail,
        "evaluations": evaluations,
        "next_question": public_question(nxt) if nxt else None,
        "reason": reason,
    }


def learning_path(sessions, find_question):
    """Personal plan from past sessions. `sessions` come from db.get_sessions (oldest first)."""
    if not sessions:
        return {"has_data": False, "message": "Complete a mock interview to get your learning path."}
    scores = [s["summary"]["avg_overall_score"] for s in sessions]
    theta = 0.0
    weak_count = {}
    by_difficulty = {"easy": [], "medium": [], "hard": []}
    for s in sessions:
        for ev in s["evaluations"]:
            q = find_question(ev.get("question_id")) if ev.get("question_id") else None
            d = (q or {}).get("difficulty", "medium")
            theta = update_ability(theta, d, ev["overall_score"])
            by_difficulty.setdefault(d, []).append(ev["overall_score"])
            for m in ev.get("missed_keywords", [])[:5]:
                weak_count[m] = weak_count.get(m, 0) + 1
    fillers, delays, star, tones = [], [], [], {}
    for s in sessions:
        for ev in s["evaluations"]:
            ins = ev.get("insights") or {}
            if "fillers" in ins and ins.get("words", 0) >= 15:
                fillers.append(ins["fillers"]["per_100_words"])
            if "star" in ins:
                star.append(ins["star"]["covered"])
            tl = (ev.get("speech") or {}).get("tone_label")
            if tl and tl != "not measured":
                tones[tl] = tones.get(tl, 0) + 1
            d = (ev.get("timing") or {}).get("delay_s")
            if d is not None:
                delays.append(d)
    habits = {
        "filler_per_100_words": round(sum(fillers) / len(fillers), 1) if fillers else None,
        "avg_response_delay_s": round(sum(delays) / len(delays), 1) if delays else None,
        "avg_star_parts": round(sum(star) / len(star), 1) if star else None,
        "voice_tone": tones,
    }
    last3 = scores[-3:]
    prev3 = scores[-6:-3]
    if prev3:
        diff = sum(last3) / len(last3) - sum(prev3) / len(prev3)
        trend = "improving" if diff >= 3 else "declining" if diff <= -3 else "steady"
    elif len(scores) >= 2:
        trend = "improving" if scores[-1] - scores[0] >= 3 else "declining" if scores[-1] - scores[0] <= -3 else "steady"
    else:
        trend = "just started"
    dims = {
        "Relevance": "avg_relevance",
        "Keyword Coverage": "avg_keyword_coverage",
        "Confidence": "avg_confidence",
        "Clarity": "avg_clarity",
    }
    avg = {label: sum(s["summary"][k] for s in sessions) / len(sessions) for label, k in dims.items()}
    weakest = min(avg, key=avg.get)
    topics = [t for t, _c in sorted(weak_count.items(), key=lambda kv: -kv[1])[:5]]
    rec = target_difficulty(theta)
    steps = []
    advice = {
        "Relevance": "Start each answer by directly answering the question, then add details.",
        "Keyword Coverage": "Revise the key concepts before practising: say the technical terms out loud.",
        "Confidence": "Remove filler and hedging words, and add one real example from your projects.",
        "Clarity": "Use shorter sentences: one idea per sentence, then a short example.",
    }
    steps.append(f"Focus on {weakest.lower()} (your lowest average, {avg[weakest]:.0f}%). " + advice[weakest])
    if topics:
        steps.append("Revise these concepts you missed most often: " + ", ".join(topics) + ".")
    if habits["filler_per_100_words"] is not None and habits["filler_per_100_words"] >= 3:
        steps.append(
            f"Filler words: about {habits['filler_per_100_words']} per 100 words across your answers. Pause silently instead of saying um or like."
        )
    if habits["avg_response_delay_s"] is not None and habits["avg_response_delay_s"] > 15:
        steps.append(
            f"You take about {habits['avg_response_delay_s']:.0f} seconds to start answering. Practise opening with the main point within 5-10 seconds."
        )
    if habits["avg_star_parts"] is not None and habits["avg_star_parts"] < 3:
        steps.append(
            "Your behavioral answers cover about %.1f of the 4 STAR parts. Add Situation, Task, Action and Result."
            % habits["avg_star_parts"]
        )
    if habits["voice_tone"].get("monotone", 0) > sum(habits["voice_tone"].values()) / 2:
        steps.append("Your voice is often monotone. Vary your pitch on key words.")
    steps.append(f"Next practice level: {rec}. Use the adaptive interview so the questions follow your level.")
    if trend == "declining":
        steps.append("Your recent scores dropped. Go back one difficulty level and rebuild the basics.")
    elif trend == "improving":
        steps.append("Your scores are rising. Try a harder role or add behavioral questions.")
    return {
        "has_data": True,
        "level": level_name(theta),
        "ability": round(theta, 2),
        "trend": trend,
        "sessions": len(sessions),
        "latest_score": scores[-1],
        "best_score": max(scores),
        "weakest_dimension": weakest,
        "weak_topics": topics,
        "recommended_difficulty": rec,
        "habits": habits,
        "average_by_difficulty": {k: round(sum(v) / len(v), 1) for k, v in by_difficulty.items() if v},
        "next_steps": steps,
    }
