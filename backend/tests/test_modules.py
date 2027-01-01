"""
Unit tests for the six core modules (real code, no stubs).
Run from the project root:   python backend/tests/test_modules.py
"""

import io
import os
import sys
import tempfile
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db")

import pdfplumber
from modules import interview_engine as ie
from modules import matcher, pdf_report, proctor, resume_parser, voice_input, speech_analysis, semantic

PASSED = 0


def check(cond, msg):
    global PASSED
    assert cond, "FAILED: " + msg
    PASSED += 1


# ---------------- resume_parser ----------------
all_skills, taxonomy = resume_parser.load_skill_taxonomy()
check(len(all_skills) > 100 and "python" in all_skills and isinstance(taxonomy, dict), "taxonomy loads")
check(all_skills == sorted(all_skills, key=lambda s: (-len(s), s)), "skills sorted longest-first")

text = (
    "Skills: Python, SQL, Pandas, scikit-learn, Git, C, R\nBuilt a REST API with Flask and "
    "React.js frontend. Digital marketing intern. We want to go to market. R&D team. "
    "Excel in teamwork. Dr. R. Sharma mentored me. Experience with Node JS, JavaScript and nlp."
)
sk = resume_parser.extract_skills(text, all_skills)
for expected in [
    "python",
    "sql",
    "pandas",
    "scikit-learn",
    "git",
    "flask",
    "react",
    "node.js",
    "javascript",
    "nlp",
    "rest api",
    "c",
    "r",
    "teamwork",
]:
    check(expected in sk, f"skill '{expected}' extracted")
check("java" not in sk, "java not matched inside javascript")
check("go" not in sk, "'go to market' does not match Go")
check("excel" not in sk, "'Excel in teamwork' (verb) does not match the Excel tool")
check(
    "Excel" in "Excel" and "excel" in resume_parser.extract_skills("Tools: Excel, Tableau", all_skills), "'Excel' in a skill list matches"
)
check(
    "git" not in resume_parser.extract_skills("digital marketing and legitimate work", all_skills),
    "no substring false positive (git in digital/legitimate)",
)
check(
    "c++" in resume_parser.extract_skills("Languages: C++ and C#", all_skills)
    and "c#" in resume_parser.extract_skills("Languages: C++ and C#", all_skills),
    "c++ and c# matched",
)
check(resume_parser.extract_skills("", all_skills) == [], "empty text -> no skills")

grouped = resume_parser.categorize_skills(["python", "pandas", "git", "mystery"], taxonomy)
check(
    grouped["Programming Languages"] == ["python"] and "pandas" in grouped["Data Science & Analytics"] and grouped["Other"] == ["mystery"],
    "categorize_skills groups + 'Other'",
)
check(all(v for v in grouped.values()), "no empty categories returned")

# real file formats
from reportlab.pdfgen import canvas

buf = io.BytesIO()
c = canvas.Canvas(buf)
c.drawString(72, 750, "Uma N. B.Tech CSE. Skills: Python, SQL, Machine Learning, Docker")
c.save()
pdf_text = resume_parser.extract_text(io.BytesIO(buf.getvalue()), "resume.pdf")
check("Python" in pdf_text and "Docker" in pdf_text, "PDF text extracted")

import docx

d = docx.Document()
d.add_paragraph("Experience: built NLP pipeline with spaCy and scikit-learn")
t = d.add_table(rows=1, cols=2)
t.rows[0].cells[0].text = "Skills"
t.rows[0].cells[1].text = "TensorFlow, Kubernetes"
dbuf = io.BytesIO()
d.save(dbuf)
docx_text = resume_parser.extract_text(io.BytesIO(dbuf.getvalue()), "resume.docx")
check("spaCy" in docx_text and "TensorFlow" in docx_text, "DOCX paragraphs AND table cells extracted")
check("Python" in resume_parser.extract_text(io.BytesIO("Python, SQL é".encode("cp1252")), "r.txt"), "TXT with non-UTF8 bytes decoded")
check("Python" in resume_parser.extract_text(b"Python developer", "r.txt"), "raw bytes accepted")
try:
    resume_parser.extract_text(io.BytesIO(b"x"), "resume.exe")
    check(False, "unsupported type must raise")
except ValueError:
    check(True, "unsupported file type rejected")

# ---------------- matcher ----------------
check(matcher.tfidf_similarity("python flask api", "python flask api") > 0.99, "identical texts ~1.0")
check(matcher.tfidf_similarity("python flask api", "cooking recipe pasta") == 0.0, "unrelated texts 0.0")
check(
    matcher.tfidf_similarity("", "abc") == 0.0 and matcher.tfidf_similarity("the and of", "a the") == 0.0, "empty / stop-word-only handled"
)
pct, matched, missed = matcher.keyword_coverage(
    "Threads are CPU bound; use multiprocessing.", ["cpu-bound", "multiprocessing", "gil", "thread"]
)
check(pct == 75.0 and missed == ["gil"] and "cpu-bound" in matched, "keyword coverage: hyphen/plural tolerant")
check(matcher.keyword_coverage("digital world", ["git"])[0] == 0.0, "coverage uses word boundaries")

res = matcher.resume_jd_match("python sql git", "need python sql docker", ["python", "sql", "git"], ["python", "sql", "docker"])
check(
    res["matched_skills"] == ["python", "sql"] and res["missing_skills"] == ["docker"] and res["extra_skills"] == ["git"],
    "match/missing/extra skills correct",
)
check(res["skill_overlap_score"] == 66.7, "skill overlap = 2/3")
check(
    abs(res["final_score"] - (0.8 * res["skill_overlap_score"] + 0.2 * res["text_match_score"])) < 0.11,
    "final = 80% skills + 20% calibrated text similarity",
)
check(
    res["text_match_score"] == min(100.0, round(res["tfidf_score"] / (100 * matcher.TFIDF_FULL_MARKS_AT) * 100, 1)),
    "text similarity is the raw cosine calibrated so 0.20 counts as a full match",
)
check(
    set(res) >= {"final_score", "skill_overlap_score", "tfidf_score", "matched_skills", "missing_skills", "extra_skills"},
    "all keys app.py reads are present",
)
check(matcher.resume_jd_match("a", "b", [], [])["warning"] is not None, "no-JD-skills warning")
full = matcher.resume_jd_match("python sql", "python sql", ["python", "sql"], ["python", "sql"])
check(full["final_score"] > 90, "identical resume/JD scores high")

# ---------------- interview_engine ----------------
roles = ie.get_available_roles()
check(
    len(roles) == 14 and "Python Developer" in roles and "Backend Developer" in roles,
    "14 roles available (8 with own questions + 6 alias roles)",
)
check(len(ie._load_bank()) == 101, "101 questions in the bank")
qs = ie.get_questions("Python Developer", "technical", 3, difficulty="easy")
check(
    0 < len(qs) <= 3 and all(q["type"] == "technical" and q["difficulty"] == "easy" for q in qs), "get_questions filters type + difficulty"
)
check(len(ie.get_questions("Python Developer", "all", 100, difficulty="all")) == 16, "all Python questions returned")
check(ie.get_questions("Nope", "all", 3) == [], "unknown role -> empty list")
check(all({"id", "type", "question", "model_answer"} <= set(q) for q in ie._load_bank()), "every question has the keys app.py reads")

bank = {q["id"]: q for q in ie._load_bank()}
q = bank["py05"]
good = ie.evaluate_answer(q, q["model_answer"])
weak = ie.evaluate_answer(q, "I think it is something about threads, maybe. I am not sure, um, basically.")
off = ie.evaluate_answer(q, "My favourite food is biryani and I like cricket in the evening with friends.")
empty = ie.evaluate_answer(q, "   ")
check(good["overall_score"] > 85, "model answer scores high")
check(weak["overall_score"] < good["overall_score"] - 30, "weak/hedgy answer scores much lower")
check(off["overall_score"] < 20, "fluent but off-topic answer scores very low")
check(empty["overall_score"] == 0 and empty["feedback"], "empty answer -> 0 with feedback")
check(
    any("filler" in f.lower() for f in weak["feedback"]) and any("hedg" in f.lower() for f in weak["feedback"]),
    "feedback names fillers and hedging",
)
check(
    set(good)
    >= {
        "question",
        "overall_score",
        "relevance_score",
        "keyword_coverage",
        "confidence_score",
        "clarity_score",
        "matched_keywords",
        "missed_keywords",
        "feedback",
    },
    "evaluation has every key app.py reads",
)
check(
    all(0 <= good[k] <= 100 for k in ("overall_score", "relevance_score", "keyword_coverage", "confidence_score", "clarity_score")),
    "scores within 0-100",
)
beh = bank["py09"]
check(
    any(
        "STAR" in f
        for f in ie.evaluate_answer(beh, "It was hard and I fixed it somehow after a while of looking at the code and the logs again.")[
            "feedback"
        ]
    ),
    "behavioral answers get STAR feedback",
)
custom = {"id": "custom_1", "type": "technical", "question": "Q?", "model_answer": "generators yield lazily"}
check(ie.evaluate_answer(custom, "generators yield values lazily")["overall_score"] >= 0, "question without 'keywords' key does not crash")

evs = [ie.evaluate_answer(bank[i], bank[i]["model_answer"]) for i in ("py01", "py02")] + [empty]
summ = ie.summarize_session(evs)
check(
    set(summ)
    >= {
        "avg_overall_score",
        "avg_relevance",
        "avg_keyword_coverage",
        "avg_confidence",
        "avg_clarity",
        "strongest_question",
        "strongest_score",
        "weakest_question",
        "weakest_score",
    },
    "summary has every key app.py/dashboard reads",
)
check(summ["weakest_score"] == 0 and summ["weakest_question"] == empty["question"], "weakest identified")
check(ie.summarize_session([])["avg_overall_score"] == 0.0, "empty session summary safe")

# ---------------- proctor ----------------
check(isinstance(proctor.PROCTOR_AVAILABLE, bool), "PROCTOR_AVAILABLE flag")
if proctor.PROCTOR_AVAILABLE:
    import cv2
    import numpy as np

    enc = lambda a: cv2.imencode(".jpg", a)[1].tobytes()
    check(
        proctor.run_presence_check(enc(np.full((300, 300, 3), 180, np.uint8)))["severity"] == "warning", "blank frame -> warning (no face)"
    )
    try:
        face = cv2.imread(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "face.jpg"))
        assert face is not None
        one = proctor.run_presence_check(enc(face))
        check(one["face_count"] == 1 and one["severity"] == "ok", "real face photo -> 1 face, ok")
        two = proctor.run_presence_check(enc(np.hstack([face, face])))
        check(two["face_count"] == 2 and two["severity"] == "error", "two faces -> error")
    except AssertionError:
        check(False, "tests/fixtures/face.jpg is missing")
    try:
        proctor.run_presence_check(b"not an image")
        check(False, "bad image must raise")
    except ValueError:
        check(True, "undecodable snapshot raises ValueError")

# ---------------- voice_input ----------------
check(isinstance(voice_input.VOICE_AVAILABLE, bool), "VOICE_AVAILABLE flag")
text_out, err = voice_input.transcribe_audio(b"")
check(text_out is None and err, "empty audio -> (None, error)")
if voice_input.VOICE_AVAILABLE:
    w = io.BytesIO()
    with wave.open(w, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(b"\x00\x00" * 8000)
    t2, e2 = voice_input.transcribe_audio(w.getvalue())
    check((t2 is None) != (e2 is None), "transcribe returns exactly one of (text, error)")
    check(voice_input.transcribe_audio(b"garbage")[0] is None, "garbage audio handled without crashing")

# ---------------- pdf_report ----------------
evs2 = [ie.evaluate_answer(bank["py01"], bank["py01"]["model_answer"]), ie.evaluate_answer(bank["py01"], "")]
pdf = pdf_report.generate_session_pdf("Python <Dev> & Co", ie.summarize_session(evs2), evs2)
check(pdf[:4] == b"%PDF", "PDF signature")
with pdfplumber.open(io.BytesIO(pdf)) as doc:
    pdf_text = " ".join((pg.extract_text() or "") for pg in doc.pages)
check("Scorecard" in pdf_text and "Python <Dev> & Co" in pdf_text, "PDF content readable (special chars safe)")
check("Q2." in pdf_text, "PDF lists every question")

# ---------------- speech_analysis ----------------
import numpy as np


def _wav(segments, rate=16000, amp=0.3):
    parts = []
    for kind, secs in segments:
        n = int(rate * secs)
        t = np.arange(n) / rate
        parts.append(amp * np.sin(2 * np.pi * 200 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t)) if kind == "s" else np.zeros(n))
    x = np.concatenate(parts) + np.random.RandomState(1).randn(sum(int(rate * s_) for _, s_ in segments)) * 0.002
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()


aud = speech_analysis.analyze_audio(_wav([("n", 0.5), ("s", 3), ("n", 1.0), ("s", 3), ("n", 2.5), ("s", 3), ("n", 0.5)]))
check(
    aud["pause_count"] == 2 and aud["long_pause_count"] == 1 and 2.3 < aud["longest_pause_s"] < 2.8,
    "pauses detected and long pause flagged (leading/trailing silence ignored)",
)
check(8.5 < aud["speaking_s"] < 9.6 and abs(aud["duration_s"] - 13.5) < 0.05, "speaking time and duration measured")
rep_ok = speech_analysis.communication_report(aud, 28)
check(rep_ok["pace_label"] == "good" and 90 < rep_ok["communication_score"] <= 100, "good pace scores high")
rep_fast = speech_analysis.communication_report(speech_analysis.analyze_audio(_wav([("s", 6)])), 40)
check(rep_fast["pace_label"] == "fast" and rep_fast["communication_score"] < 70, "too-fast speech penalised")
rep_slow = speech_analysis.communication_report(speech_analysis.analyze_audio(_wav([("s", 10)])), 12)
check(rep_slow["pace_label"] == "slow" and any("slow" in f for f in rep_slow["feedback"]), "slow speech flagged")
quiet = speech_analysis.communication_report(speech_analysis.analyze_audio(_wav([("s", 4)], amp=0.01)), 10)
check(any("quiet" in f for f in quiet["feedback"]), "quiet voice flagged")
check(
    speech_analysis.communication_report(speech_analysis.analyze_audio(_wav([("n", 3)])), 0)["communication_score"] == 0.0,
    "silence scores 0",
)
for bad in (b"junk", _wav([("s", 0.1)])):
    try:
        speech_analysis.analyze_audio(bad)
        check(False, "bad/short audio must raise")
    except ValueError:
        check(True, "unreadable / too-short audio rejected")

ev_voice = ie.evaluate_answer(bank["py05"], bank["py05"]["model_answer"], speech=aud)
ev_text = ie.evaluate_answer(bank["py05"], bank["py05"]["model_answer"])
check(
    "communication_score" in ev_voice and "speech" in ev_voice and "communication_score" not in ev_text,
    "voice answers get a communication score, typed answers do not",
)
check(
    abs(ev_voice["overall_score"] - (0.9 * ev_text["overall_score"] + 0.1 * ev_voice["communication_score"])) < 0.11,
    "communication carries exactly 10% of the overall score",
)
summ2 = ie.summarize_session([ev_voice, ev_text])
check(
    summ2["voice_answers"] == 1 and "avg_communication" in summ2 and "avg_communication" not in ie.summarize_session([ev_text]),
    "summary reports communication only when voice answers exist",
)

# ---------------- semantic (optional Sentence-Transformers) ----------------
check(semantic.is_enabled() is False and semantic.semantic_similarity("a b", "c d") is None, "semantic scoring is off by default")


class _FakeModel:
    def encode(self, texts, normalize_embeddings=True):
        return np.array([[1.0, 0.0], [0.8, 0.6]])


lex = ie.evaluate_answer(bank["py05"], "A lock in CPython stops several threads running Python code at once.")
semantic._MODEL_OVERRIDE = _FakeModel()
sem = ie.evaluate_answer(bank["py05"], "A lock in CPython stops several threads running Python code at once.")
semantic._MODEL_OVERRIDE = None
check(
    abs(sem["relevance_score"] - (lex["relevance_score"] + 100) / 2) < 0.11,
    "semantic similarity is averaged with TF-IDF relevance when enabled (model injected)",
)
check(
    ie.evaluate_answer(bank["py05"], "A lock in CPython stops several threads running Python code at once.")["relevance_score"]
    == lex["relevance_score"],
    "back to TF-IDF only when the model is removed",
)

# ---------------- progress PDF ----------------
sessions_ = [
    {"timestamp": "2026-11-21 10:00", "role": "Python Developer", "summary": ie.summarize_session(evs), "evaluations": evs},
    {"timestamp": "2026-11-22 10:00", "role": "Python Developer", "summary": ie.summarize_session(evs2), "evaluations": evs2},
]
apt_ = [{"timestamp": "2026-11-25 09:00", "category": "coding", "score": 4, "total": 4, "percent": 100.0}]
ppdf = pdf_report.generate_progress_pdf("uma", sessions_, apt_)
with pdfplumber.open(io.BytesIO(ppdf)) as doc:
    ptxt = " ".join((pg.extract_text() or "") for pg in doc.pages)
    n_img = sum(len(pg.images) for pg in doc.pages)
check(ppdf[:4] == b"%PDF" and "Progress Report" in ptxt and n_img >= 2, "progress PDF contains the graphs")
check(pdf_report.generate_progress_pdf("new", [], [])[:4] == b"%PDF", "progress PDF for a user with no data")

print(f"All {PASSED} module checks passed.")
