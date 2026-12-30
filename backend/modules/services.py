"""
Service layer shared by the Streamlit app and the FastAPI/React web app, so both behave
identically (same question selection, same scoring, same persistence).
"""

import random

from modules import aptitude, db
from modules.interview_engine import evaluate_answer, get_questions, summarize_session
from modules.matcher import resume_jd_match
from modules.resources import get_resources, practice_topics
from modules.resume_entities import extract_profile
from modules.resume_link import build_weights, infer_level, rank_questions
from modules.resume_score import domain_profile, score_resume, suggest_roles
from modules.resume_parser import (categorize_skills, extract_skills, extract_text,
                                   load_skill_taxonomy)


# ---------------------------------------------------------------- resume
from modules.resume_tips import improvement_tips


def resolve_target(jd_text="", role="", domain="", categories=None):
    """Decide what the resume is compared with. Nothing is mandatory.
    Priority: pasted job description > chosen job role > chosen job domain > no target (resume score only)."""
    jd_text = (jd_text or "").strip()[:20000]
    if categories is None:
        try:
            categories = db.list_categories()
        except Exception:
            categories = []
    all_skills, _tax = load_skill_taxonomy()
    if jd_text:
        return {"source": "job description", "label": role or "your job description", "jd_text": jd_text}
    if role:
        for c in categories:
            if c["name"] == role:
                return {"source": "job role", "label": c["name"], "jd_text": c["jd_text"]}
    if domain:
        skills = domain_profile(domain, categories, all_skills)
        if skills:
            return {"source": "job domain", "label": domain,
                    "jd_text": f"Typical skills for {domain} roles: " + ", ".join(skills) + "."}
    return None


def analyze_resume(file, filename, jd_text="", role="", domain=""):
    """Full resume analysis. The resume score needs no job information; the job match is added when a job
    description, role or domain is given. Raises ValueError for unreadable/too-short resumes."""
    resume_text = extract_text(file, filename)
    if len(resume_text.strip()) < 20:
        raise ValueError("Could not extract readable text from this file — it may be a scanned/image-based "
                         "PDF with no selectable text. Export your resume as a text-based PDF or DOCX.")
    all_skills, taxonomy = load_skill_taxonomy()
    resume_skills = extract_skills(resume_text, all_skills)
    profile = extract_profile(resume_text)
    level, level_reason = infer_level(resume_text, profile)
    try:
        categories = db.list_categories()
    except Exception:                          # a database problem must never block the resume score
        categories = []
    target = resolve_target(jd_text, role, domain, categories)

    result, resources, tips = None, {}, improvement_tips(resume_text, None)
    if target:
        soft = set(taxonomy.get("Soft Skills", []))
        jd_all = extract_skills(target["jd_text"], all_skills)
        jd_skills = [s for s in jd_all if s not in soft]            # technical skills decide the match
        tech_resume = [s for s in resume_skills if s not in soft]
        result = resume_jd_match(resume_text, target["jd_text"], tech_resume, jd_skills)
        result["soft_skills_in_job"] = [s for s in jd_all if s in soft]
        result["soft_skills_in_resume"] = [s for s in jd_all if s in soft and s in set(resume_skills)]
        resources = {s: get_resources(s) for s in result["missing_skills"][:8]}
        tips = improvement_tips(resume_text, result["missing_skills"])
    return {
        "resume_score": score_resume(resume_text, resume_skills, profile, taxonomy),
        "target": ({"source": target["source"], "label": target["label"]} if target else None),
        "result": result,
        "suggested_roles": suggest_roles(resume_skills, categories, all_skills, k=6),
        "resume_skills": resume_skills,
        "skills_by_category": categorize_skills(resume_skills, taxonomy),
        "profile": profile,
        "level": level,
        "level_reason": level_reason,
        "resources": resources,
        "resume_tips": tips,
    }


def analyze_and_save(user_id, file, filename, jd_text="", role="", domain=""):
    """analyze_resume + store it in the user's history + compare with the previous analysis."""
    from modules.bullet_tips import bullet_tips
    out = analyze_resume(file, filename, jd_text, role, domain)
    resume_text = extract_text(file, filename)
    out["bullet_tips"] = bullet_tips(resume_text)
    from modules.ats_preview import ats_preview
    gap = None
    if (filename or "").lower().endswith(".pdf"):
        from modules.resume_parser import pdf_layout_hint
        gap = pdf_layout_hint(file if isinstance(file, (bytes, bytearray)) else getattr(file, "getvalue", lambda: b"")())
    out["ats_preview"] = ats_preview(resume_text, out["resume_skills"], gap)
    prev = db.list_resume_analyses(user_id)
    try:
        aid = db.save_resume_analysis(user_id, filename, out)
    except Exception:                                  # history is a bonus, never block the analysis
        aid = None
    out["history"] = {"id": aid, "previous_score": prev[-1]["score"] if prev else None,
                      "delta": (out["resume_score"]["score"] - prev[-1]["score"]) if prev else None,
                      "count": len(prev) + (1 if aid else 0)}
    return out


def import_questions_csv(text, admin_id):
    """Bulk-add custom interview questions. Columns: role,type,difficulty,question,model_answer,keywords
    (keywords separated by ; or |). Returns {'added': n, 'errors': [...]}; bad rows are skipped, never fatal."""
    import csv
    import io
    text = text.replace("\x00", " ").lstrip("\ufeff")
    try:
        reader = csv.DictReader(io.StringIO(text))
        cols = {(f or "").strip().lower() for f in (reader.fieldnames or [])}
    except csv.Error:
        raise ValueError("This file is not a valid CSV file.")
    need = {"role", "type", "difficulty", "question", "model_answer", "keywords"}
    if need - cols:
        raise ValueError("CSV needs the columns: role, type, difficulty, question, model_answer, keywords")
    added, errors = 0, []
    rows = iter(reader)
    for i in range(2, 502):                    # at most 500 data rows
        try:
            row = next(rows)
        except StopIteration:
            break
        except csv.Error as e:
            errors.append(f"Row {i}: unreadable line ({e})")
            break
        row = {k: v for k, v in row.items() if k is not None}      # extra cells in a row have no column name
        row = {(k or "").strip().lower(): (v if isinstance(v, str) else "").strip() for k, v in row.items()}
        kws = [k.strip() for k in row["keywords"].replace("|", ";").split(";") if k.strip()]
        try:
            if row["type"] not in ("technical", "behavioral") or row["difficulty"] not in ("easy", "medium", "hard"):
                raise ValueError("type must be technical/behavioral and difficulty easy/medium/hard")
            if not (row["role"] and len(row["question"]) >= 10 and len(row["model_answer"]) >= 20 and kws):
                raise ValueError("role, a question (10+ chars), a model answer (20+ chars) and keywords are required")
            db.add_question(row["role"][:80], row["type"], row["difficulty"], row["question"][:500],
                            row["model_answer"][:3000], kws[:12], admin_id)
            added += 1
        except Exception as e:
            errors.append(f"Row {i}: {e}")
    else:
        try:
            if next(rows, None) is not None:
                errors.append("Only the first 500 rows are imported at once.")
        except csv.Error:
            pass
    return {"added": added, "errors": errors[:20]}


# ---------------------------------------------------------------- interview
def all_roles():
    from modules.interview_engine import get_available_roles
    return sorted(set(get_available_roles()) | set(db.custom_roles()))


def question_pool(role, category="all", difficulty="all"):
    """Built-in bank + admin-added questions for a role."""
    try:
        base = get_questions(role, category, 100, difficulty=difficulty)
    except Exception:
        base = []
    pool, seen = [], set()
    for q in list(base) + db.get_custom_questions(role, category, difficulty):
        if q["id"] in seen:
            continue
        seen.add(q["id"])
        pool.append(q)
    return pool


def build_interview_questions(role, category, num_q, difficulty, matched=None, missing=None, use_resume=False,
                              level=None, company_type=None):
    """Built-in bank + admin-added questions; optionally ranked by the resume analysis and the target
    company. Returns (questions, number_targeted_at_resume_skills)."""
    from modules.company_profiles import focus_weights
    pool = question_pool(role, category, difficulty)
    if not pool:
        return [], 0
    use = bool(use_resume and (matched or missing))
    weights = dict(focus_weights(company_type))
    if use:
        weights.update(build_weights(matched, missing))        # resume gaps outweigh the company focus
    if weights:
        picked, hits = rank_questions(pool, weights, num_q, level=level)
        return picked, (hits if use else 0)
    random.shuffle(pool)
    return pool[:num_q], 0


def adaptive_next(user_id, role, answers, total, level=None, company_type=None, matched=None, missing=None, pace=None):
    """One step of the adaptive interview (stateless: the client sends every answer given so far)."""
    from modules.adaptive import adaptive_step, start_theta
    from modules.company_profiles import focus_weights
    pool = question_pool(role)
    if not pool:
        raise LookupError("No questions available for this role.")
    past = db.get_sessions(user_id)[-5:]
    past_avg = sum(s["summary"]["avg_overall_score"] for s in past) / len(past) if past else None
    weights = dict(focus_weights(company_type))
    weights.update(build_weights(matched, missing))
    return adaptive_step(pool, answers, total, evaluate_answer, find_question,
                         theta0=start_theta(level, past_avg), weights=weights or None,
                         pace=pace or db.get_prefs(user_id)["pace"])


def learning_path_for_user(user_id):
    from modules.adaptive import learning_path
    return learning_path(db.get_sessions(user_id), find_question)


def get_preferences(user_id):
    return db.get_prefs(user_id)


def save_preferences(user_id, feedback_detail, pace, pressure_seconds):
    """Returns an error message, or None when saved."""
    if feedback_detail not in ("concise", "detailed"):
        return "Feedback detail must be 'concise' or 'detailed'."
    if pace not in ("gentle", "standard", "fast"):
        return "Learning pace must be 'gentle', 'standard' or 'fast'."
    try:
        seconds = int(pressure_seconds)
    except (TypeError, ValueError):
        return "The time limit must be a number of seconds."
    if not 30 <= seconds <= 600:
        return "The time limit must be between 30 and 600 seconds."
    db.set_prefs(user_id, feedback_detail, pace, seconds)
    return None


def timing_feedback(delay_s, time_s, limit_s):
    """Feedback on response delay and time pressure (measured in the browser). None if nothing was measured."""
    import math
    try:
        delay = None if delay_s is None else float(delay_s)
        used = None if time_s is None else float(time_s)
        limit = None if limit_s is None else float(limit_s)
    except (TypeError, ValueError):
        return None
    if any(v is not None and not math.isfinite(v) for v in (delay, used, limit)):
        return None
    if delay is None and used is None:
        return None
    tips = []
    if delay is not None and delay > 20:
        tips.append(f"You took {delay:.0f} seconds to start answering. In a real interview, begin within about 5-10 seconds: "
                    "say the core idea first, then add details.")
    if limit and used is not None and used > limit:
        tips.append(f"You went over the {limit:.0f} second limit ({used:.0f}s). Practise finishing your point in time.")
    elif limit and used is not None and used <= limit and (delay is None or delay <= 20):
        tips.append(f"Good time management: you answered within {limit:.0f} seconds.")
    return {"timing": {"delay_s": delay, "time_s": used, "limit_s": limit}, "feedback": tips}


def find_question(question_id):
    """Look a question up by id in the built-in bank or the admin-added questions."""
    from modules.interview_engine import _load_bank
    for q in _load_bank():
        if q["id"] == question_id:
            return dict(q)
    if str(question_id).startswith("custom_"):
        for q in db.get_custom_questions(None, "all", "all"):
            if q["id"] == question_id:
                return q
    return None


def public_question(q):
    """What a candidate may see BEFORE answering (no model answer, no keywords)."""
    return {"id": q["id"], "role": q.get("role"), "type": q["type"],
            "difficulty": q.get("difficulty", "medium"), "question": q["question"]}


def evaluate_submission(user_id, role, answers, missing_skills=None, integrity=None):
    """answers: [{"id", "answer", "speech"(optional audio metrics)}].
    Evaluates, stores the session, returns everything the UI needs."""
    evaluations, questions = [], []
    for a in answers:
        q = find_question(a["id"])
        if q is None:
            raise KeyError(f"Unknown question id: {a['id']}")
        questions.append(q)
        ev = evaluate_answer(q, a.get("answer", ""), speech=a.get("speech"))
        timing = timing_feedback(a.get("delay_s"), a.get("time_s"), a.get("limit_s"))
        if timing:
            ev["timing"] = timing["timing"]
            ev["feedback"] = ev["feedback"] + timing["feedback"]
        evaluations.append(ev)
    if not evaluations:
        raise ValueError("No answers submitted.")
    summary = summarize_session(evaluations)
    summary["answered"] = sum(1 for a in answers if (a.get("answer") or "").strip() or a.get("speech"))
    if integrity is not None:
        from modules.proctor import integrity_summary
        summary["integrity"] = integrity_summary(
            integrity.get("events"), integrity.get("frames_checked", 0),
            integrity.get("duration_s", 0), integrity.get("monitored", True))
        if integrity.get("monitored", True):
            from modules.body_language import body_language_summary
            summary["body_language"] = body_language_summary(integrity.get("frames"))
    if db.has_consent(user_id):      # the answer text is kept only for users who allowed review
        typed = {a.get("id"): (a.get("answer") or "")[:4000] for a in answers}
        for ev in evaluations:
            ev["answer_text"] = typed.get(ev.get("question_id"), "")
    session_id = db.add_session_returning_id(user_id, role, summary, evaluations)
    from modules import revision
    revision.enqueue(user_id, questions, evaluations)       # weak answers come back for spaced revision
    return {
        "session_id": session_id, "summary": summary, "evaluations": evaluations,
        "model_answers": {q["id"]: q["model_answer"] for q in questions},
        "practice_topics": [{"topic": t, "resources": get_resources(t)}
                            for t in practice_topics(evaluations, missing_skills)],
    }


# ---------------------------------------------------------------- dashboard
def dashboard(user_id):
    from modules.resources import aggregate_missed
    sessions = db.get_sessions(user_id)
    apt = db.get_aptitude_results(user_id)
    dims = {}
    if sessions:
        keys = {"Relevance": "avg_relevance", "Keyword Coverage": "avg_keyword_coverage",
                "Confidence": "avg_confidence", "Clarity": "avg_clarity"}
        dims = {label: round(sum(s["summary"][k] for s in sessions) / len(sessions), 1)
                for label, k in keys.items()}
    return {
        "sessions": [{"id": s["id"], "timestamp": s["timestamp"], "role": s["role"], "summary": s["summary"]}
                     for s in sessions],
        "aptitude": apt,
        "dimension_averages": dims,
        "learning_path": learning_path_for_user(user_id),
        "missed_concepts": [{"topic": t, "count": c, "resources": get_resources(t)}
                            for t, c in aggregate_missed(sessions)[:8]],
    }


# ---------------------------------------------------------------- aptitude
def public_aptitude_question(q):
    return {"id": q["id"], "category": q["category"], "question": q["question"], "options": q["options"]}


def grade_aptitude_submission(user_id, category, answers):
    """answers: {question_id: selected_option_index | None}. Grades by id, saves, returns result."""
    bank = {q["id"]: q for q in aptitude.load_bank()}
    questions = [bank[i] for i in answers if i in bank]
    if not questions:
        raise ValueError("No valid aptitude questions submitted.")
    res = aptitude.grade(questions, {k: v for k, v in answers.items()})
    db.add_aptitude_result(user_id, category or "all", res["score"], res["total"], res["details"])
    return res
