# InterviewAI Pro
### Personalized Mock Interviews, Resume Analysis & AI-Powered Practice
**Final Year Major Project - B.Tech CSE**

---

> Folder map: see `docs/PROJECT_STRUCTURE.md`. All reports and guides are in `docs/`.

**Live demo:** https://interviewai-pro-uist.onrender.com (free hosting: the first load after a quiet period is slow)


## 1. Problem Statement

Students preparing for campus placements face disconnected problems:
1. They don't know how well their **resume** matches a specific job description, or what skills they're missing.
2. Generic "interview prep" tools just dump a list of questions with no real feedback on *how* the candidate answered - no sense of whether the answer was relevant, complete, confidently delivered, or clearly structured.
3. Most platforms offer no basic integrity/presence check, and typing-only answers don't reflect how a real interview actually feels.

**InterviewAI Pro** connects these into a single explainable pipeline: resume-to-JD skill gap analysis **feeds into** a personalized mock interview with optional voice answers and an offline integrity check, and every answer gets multi-dimensional, explainable AI feedback - not just a pass/fail score.

## 2. Why This Is Different From Existing Tools

| Existing tools | InterviewAI Pro |
|---|---|
| Resume checkers and interview bots are usually separate products | Single connected pipeline: resume gap → targeted mock interview |
| Black-box AI score with no explanation | Every score traces back to specific keywords, skills, or metrics |
| Requires paid API / internet-dependent large models | Fully offline NLP + CV + Speech pipeline - fast, reproducible, free |
| One-shot quiz, no history | Persistent progress dashboard with trend charts + PDF/CSV export |
| Confidence/delivery not evaluated | Filler-word detection, hedging-language detection, readability-based clarity scoring |
| Typing only | Optional offline voice-to-text answers |
| No integrity signal | Offline camera + browser integrity monitoring with a score and report (scope in Section 6) |
| Anonymous, single shared history | Accounts with login, per-user database history, delete-my-data |
| Interview practice only | Resume analysis + interview + aptitude + coding rounds in one platform |

## 3. System Architecture

```
┌──────────────────────────────────────────────────────────┐
│                     Streamlit UI (frontend/streamlit/app.py)                  │
└───────┬───────────┬────────────┬────────────┬─────────────┘
        │            │            │            │
┌───────▼──────┐ ┌───▼────────┐ ┌─▼──────────┐ ┌▼─────────────┐
│Resume Parser  │ │ Interview  │ │ Proctor     │ │ Voice Input   │
│(resume_       │ │ Engine     │ │ (proctor.py)│ │ (voice_       │
│ parser.py)    │ │(interview_ │ │ OpenCV Haar │ │  input.py)    │
│PDF/DOCX text  │ │ engine.py) │ │ cascade face│ │ PocketSphinx  │
│+ skill extract│ │Q select +  │ │ detection,  │ │ offline STT,  │
│via taxonomy   │ │ scoring    │ │ fully       │ │ fully offline │
└───────┬───────┘ └─────┬──────┘ │ offline     │ └───────────────┘
        │                │       └─────────────┘
        └────────┬───────┘
         ┌────────▼─────────────────┐      ┌─────────────────┐
         │ Matcher (matcher.py)      │      │ PDF Report        │
         │ TF-IDF + cosine similarity│      │ (pdf_report.py)   │
         │ - Resume ↔ JD similarity  │      │ reportlab, fully   │
         │ - Answer ↔ Model-answer   │      │ offline            │
         │ - Keyword/concept coverage│      └─────────────────┘
         └────────┬──────────────────┘
                   │
          ┌────────▼─────────┐
          │ Progress history   │
          │ (JSON) + CSV/PDF   │
          │ export              │
          └────────────────────┘
```

## 4. Modules

### 4.1 Resume Analyzer
- Extracts raw text from PDF / DOCX / TXT resumes (`pdfplumber`, `python-docx`)
- Extracts skills using a curated taxonomy (`backend/data/skill_taxonomy.json`) - word-boundary regex matching avoids false positives
- Blended match score: **60% skill overlap + 40% TF-IDF contextual similarity**
- Skill-distribution bar chart; warns clearly if a scanned/image PDF has no extractable text
- Education/organisation detection with spaCy (optional; regex fallback) and learning resources for missing skills (v5)
- Results are stored for the session and used to target the Mock Interview (v5)

### 4.2 AI Mock Interview
- Role-based question bank (101 questions across 8 roles, 3 difficulty levels - `backend/data/question_bank.json`) plus 6 alias roles (Backend, Frontend, Data Scientist, AI/NLP, Cloud, Software Engineer) that reuse the closest roles' questions
- Resume Analyzer with 32 job roles in 8 domains (`backend/data/job_roles.json`), searchable, with a "practise a mock interview for this role" shortcut
- Easy camera setup in the React app (Turn on camera, live preview, Check my position, clear error help); an email is required for new accounts and you can log in with username or email
- Filter by role, question type (technical/behavioral), difficulty, and count
- **Resume-targeted mode (v5):** questions mentioning skills from the resume-vs-JD analysis are ranked first, missing skills weighted higher
- After submission: practice topics and learning links for missed concepts (v5)
- Evaluates every answer on 4 dimensions: **Relevance** (TF-IDF similarity), **Keyword Coverage** (word-boundary matched concepts), **Confidence** (filler/hedge detection + length + examples), **Clarity** (Flesch reading ease)
- Specific, human-readable feedback per answer + a "see model answer" reveal for learning
- **Optional offline voice answers**: record via `st.audio_input` (native browser mic capture), transcribed offline with PocketSphinx, shown as an editable draft before submitting
- Elapsed-time tracker with a recommended time budget (a live JS countdown was deliberately avoided - see Section 6)

### 4.3 Integrity Monitoring (camera + browser)
Optional, consent-based, fully offline (OpenCV Haar cascades, no model download, no paid API).
- **FastAPI + React app (continuous):** with consent, one small camera frame is analysed every 5 seconds. Detects **no face, 2+ faces, head turned away (profile face), head low in frame, far from camera, far off-centre**. The browser also records **tab switches, window focus loss, leaving full screen, pasting and copying**, and a camera that stops.
- **Streamlit app:** a camera checkpoint photo under each question, analysed with the same engine.
- At submit the events are merged into incidents (same type within 10 s = one incident) and turned into an **integrity score (0-100), risk level (low / medium / high), incident counts and a timeline**, stored with the session and printed in the PDF report.
- Frames are decoded in memory and never saved. The report states that these are indicators for a human reviewer, **not proof of misconduct**.
- Not detected: phones, second screens, earpieces, gaze direction.

### 4.4 Aptitude Round (v5)
- 60 MCQs in `backend/data/aptitude_bank.json`: quantitative, logical reasoning, verbal ability
- Choose a section and question count; graded instantly with an explanation for every question; results saved per user

### 4.5 Coding Round (v5)
- 8 Python problems (easy/medium) graded against test cases (`backend/modules/coding.py`)
- Code runs in a separate process with a time limit, blocked imports/calls and memory limits (Linux/macOS)
- On the public site (`CODE_EXEC=off`) Python runs in the student's browser with Pyodide 0.29.4, never on the server. Those scores can be faked, so they are practice scores. Local runs execute on your own computer

### 4.6 Accounts, Database & Admin Panel (v5)
- Registration/login with salted PBKDF2 password hashing (`backend/modules/auth.py`); first account becomes admin
- SQLAlchemy database (`backend/modules/db.py`): SQLite by default, PostgreSQL/MySQL via `DATABASE_URL`
- Per-user isolation: each user only sees their own interview/aptitude/coding history; delete history / delete account
- Admin Panel: system statistics, add/deactivate/delete interview questions, promote/demote/delete users, manage job categories (templates for the Resume Analyzer)

### 4.7 Progress Dashboard
- Every completed mock session saved to the database (per user)
- Strongest/weakest dimension across all sessions and the concepts you keep missing (v5)
- Score-trend line chart, session history table, CSV export
- **PDF report export** per session (candidate info, scorecard, per-question breakdown, feedback) via `reportlab`

### 4.8 Classes and scorer check
- Faculty create a class, share the join code, set assignments with due dates, see each student's best score and download a CSV
- Students who tick the review box allow faculty to rate their typed answers without names; unticking it deletes the stored answers and ratings
- After 30 answers have two ratings, the page shows the rank correlation between the scorer and the human raters

### 4.9 Practice tools
- **Voice Interview:** questions are read aloud, answers are spoken or typed, with one follow-up about a missed idea. Speech typing needs a browser such as Chrome and may use its online speech service
- **Resume Builder:** Word or PDF download from your own text
- **Study Plan:** 14 days built from missed concepts, with calendar (.ics) export

### 4.10 Email, administration and safety
- Password reset by email is optional: set `BREVO_API_KEY` and `MAIL_FROM`. The recovery code works without it. Email addresses are not verified
- Admin audit log, paged user and question lists, question suggestions from faculty that an admin activates
- Requests over 8 MB are refused and costly routes are rate limited

## 5. Tech Stack

- **Frontend/App:** React.js (main app, prebuilt in `frontend/web/dist`) and Streamlit (older lite version)
- **Backend API:** FastAPI + Uvicorn, JWT login (`backend/api/main.py`)
- **NLP/ML:** scikit-learn (TF-IDF, cosine similarity), textstat (readability)
- **Computer Vision:** OpenCV 4.x (Haar cascade frontal + profile face detection, offline). `requirements.txt` pins `opencv-python-headless<5` because OpenCV 5.x wheels removed the cascade detector
- **Speech:** SpeechRecognition + PocketSphinx (offline STT)
- **PDF generation:** reportlab
- **File parsing:** pdfplumber, python-docx
- **Data handling:** pandas
- **Storage:** SQLAlchemy - SQLite by default; PostgreSQL/MySQL by setting `DATABASE_URL` (v5; replaces the JSON file)
- **Semantic scoring (optional):** Sentence Transformers (`SEMANTIC_SCORING=on`, model download needed)
- **NLP (optional):** spaCy `en_core_web_sm` for organisation detection (`requirements-nlp.txt`)

## 6. Limitations

Two features are intentionally scoped narrower than their names might suggest - say this plainly if asked, it reads as engineering maturity, not a gap:

- **Integrity monitoring** uses classical OpenCV Haar cascades (no deep model). It flags face-visibility and head-position problems and, in the React app, browser behaviour (tab switch, paste, full-screen exit). It cannot detect phones, second screens or gaze direction, can be fooled or give false alarms (glasses, lighting, camera angle), and its output is an indicator for a reviewer, not a verdict. In the Streamlit app it works per question (checkpoint photos), not continuously.
- **Voice Input** uses PocketSphinx, a fully offline speech engine. Its accuracy is moderate and noticeably weaker than cloud engines (Google STT, Whisper) on technical vocabulary - this was measured directly during development (see Section 7). That's why the transcript is always shown as an **editable draft**, not auto-submitted.
- **Question Timer**: a live JS countdown was deliberately *not* implemented, because Streamlit reruns the entire script on every widget interaction (including every text_area edit), which would silently reset an embedded JS timer on every keystroke - a broken feature that looks like it works until a real demo. Instead, an elapsed-time tracker (server-side, using `time.time()`) shows honest, non-resetting progress against a recommended time budget.

- **Scoring accuracy** has not been validated with enough human ratings. Treat scores as practice feedback.

## 7. Testing

Four Python test files and one React test file, run against the real code:

| File | What it checks |
|---|---|
| `backend/tests/test_modules.py` | The six core modules: skill extraction (false-positive regressions), PDF/DOCX/TXT parsing, TF-IDF matching, answer scoring, face detection on a real photo, PDF report |
| `backend/tests/test_v5.py` | Accounts, database isolation, aptitude, coding sandbox, resume-targeted ranking, learning resources |
| `backend/tests/test_proctor.py` | Camera frame analysis on a real face photo (no face, 2 faces, off-centre, head low), integrity score rules, resume tips |
| `backend/tests/test_paper_features.py` | Base-paper features: tone, STAR, voice pitch, body language, adaptive difficulty, company profiles, preferences, learning path, supervised quality model, the new API endpoints |
| `backend/tests/test_api.py` | The FastAPI endpoints: auth, interview, aptitude, coding, resume, dashboard, admin, PDFs |
| `frontend/web/tests/app.test.jsx` | React pages (vitest + jsdom; run with `cd web && npm install && npm test`) |
| `backend/tests/test_integration.py` | **Import audit** (every import in `frontend/streamlit/app.py` and `backend/modules/` resolves and every imported name exists), data files, the real Streamlit app flows end to end (register, login, real PDF resume upload, resume-targeted interview, aptitude, coding, dashboard, admin, data isolation) and a real `streamlit run` server boot |

```bash
python backend/tests/run_all.py
```

## 8. How to Run

**Windows:** double-click `START.bat`, then open `http://localhost:8000`. The first run installs everything.

**Any system:**
```bash
pip install -r requirements.txt
uvicorn api.main:app --app-dir backend --port 8000
```

- Streamlit version (older features only): `streamlit run frontend/streamlit/app.py`
- Tests: `python backend/tests/run_all.py`
- Rebuild React (needs Node.js 20): `cd frontend/web && npm ci && npm run build`
- The first account registered becomes the administrator unless `ADMIN_USERNAME` is set
- Deployment: Render (`render.yaml`) with a PostgreSQL `DATABASE_URL`. See `docs/DEPLOYMENT.md`

## 9. Project Structure
```
interviewai-pro/
├── README.md, START_HERE.txt          start here: what it is, how to run, how to upgrade
├── setup.bat  run_web.bat  run_streamlit.bat  test.bat     double-click helpers for Windows
├── requirements*.txt  runtime.txt  Dockerfile  render.yaml  ruff.toml  .github/    install, deploy, CI
│
├── backend/                            EVERYTHING THAT RUNS ON THE SERVER
│   ├── api/            FastAPI web server
│   │   ├── main.py     core endpoints (auth, resume, interview, aptitude, coding, admin), security headers, rate limits
│   │   └── extras.py   recovery, resume history, readiness, revision, simulation, faculty view, AI coach
│   ├── modules/        all the logic, shared by BOTH user interfaces (no web or UI code in here)
│   │   ├── db.py, auth.py, services.py          database, passwords/recovery, use-cases
│   │   ├── interview_engine.py, quality_model.py, speech_analysis.py, proctor.py     interview scoring, camera, voice
│   │   ├── resume_parser.py, resume_score.py, matcher.py, ats_preview.py, bullet_tips.py, resume_*.py   resume analysis
│   │   └── readiness.py, revision.py, aptitude.py, coding.py, pdf_report.py, ratelimit.py, ai_coach.py ...
│   ├── data/           question bank, skill taxonomy, 71 job roles, company profiles, trained model (JSON)
│   ├── tools/          train the quality model; scorer validation kit
│   └── tests/          Python tests (python backend/tests/run_all.py)
│
├── frontend/                           EVERYTHING THE USER SEES
│   ├── web/            React app (the main demo, served by the API at http://localhost:8000)
│   │   ├── src/pages/        one file per screen (Resume, Interview, TimedTest, Faculty, Admin ...)
│   │   ├── src/components/   shared pieces (camera, score ring, countdown, hints)
│   │   ├── tests/            React tests (vitest)
│   │   └── dist/             the built app that the server sends to the browser
│   └── streamlit/
│       └── app.py      Streamlit app (second interface, uses the same backend/modules)
│
├── e2e/                real-Chrome smoke test (npm test inside this folder)
└── docs/               reports and guides (viva Q&A, privacy, deployment, paper mapping, diagrams)
```

### Commands (always from the project folder)
| What | Command |
|---|---|
| React app + API | `uvicorn api.main:app --app-dir backend --port 8000` then open http://localhost:8000 |
| Streamlit app | `streamlit run frontend/streamlit/app.py --server.address localhost` |
| All Python tests | `python backend/tests/run_all.py` |
| React tests / rebuild | `cd frontend/web` then `npm test` / `npm run build` |

`--app-dir backend` only tells Python where the backend folder is, so imports such as `from modules import db` work
unchanged. The `.bat` files already contain these commands.

**Rule that keeps it clean:** `backend/modules/` never imports from `api/`, the Streamlit app or the React app. Both
interfaces only call `modules/services.py` and friends, so a fix in the scoring is fixed in both.

## Promised vs Implemented

| Promised (form / abstract) | Status | Where |
|---|---|---|
| Streamlit / Flask front end | Done (Streamlit) | `frontend/streamlit/app.py` |
| React.js front end | Done, with FastAPI backend | `frontend/web/`, `backend/api/main.py` (not tested in a real browser camera/mic) |
| Python 3.10+, scikit-learn | Done (TF-IDF + cosine similarity) | `backend/modules/matcher.py`, `interview_engine.py` |
| Login / registration, secure storage | Done (PBKDF2, lockout, JWT in API, SQLAlchemy) | `backend/modules/auth.py`, `db.py` |
| MySQL / PostgreSQL | Supported by `DATABASE_URL` (SQLite default) | `backend/modules/db.py` |
| Resume upload and analysis | Done (PDF/DOCX/TXT, skills, match score, missing skills) | `resume_parser.py`, `matcher.py` |
| spaCy | Optional (regex fallback) | `resume_entities.py` |
| Technical, HR, aptitude questions | Done (101 interview, 60 aptitude) | `backend/data/` |
| Mock interview, feedback, scores | Done (relevance, coverage, confidence, clarity) | `interview_engine.py` |
| Sentence Transformers | Optional mode, real model not tested here | `semantic.py` |
| Speech and communication analysis | Done (pace, pauses, volume) | `speech_analysis.py` |
| Coding assessments | Done (16 problems, restricted subprocess) | `coding.py` |
| Admin module | Done | `frontend/streamlit/app.py`, `backend/api/main.py` |
| Dashboards, graphical reports | Done (charts, session PDF, progress PDF) | `pdf_report.py` |
| Learning resources | Done | `resources.py` |
| Camera / suspicious-activity monitoring | Done: continuous in React app (5 s frames + tab/paste/full-screen events), per-question in Streamlit; integrity score + PDF section | `proctor.py`, `frontend/web/src/components/Proctor.jsx` |
| Resume improvement / ATS-style tips | Done (rule based) | `resume_tips.py` |

## 11. Future Scope

- Validate the scorer with more human ratings, then compare it with sentence-transformer scoring
- Verify email addresses at registration
- More built-in questions and roles
- Phone and second-screen detection with pretrained models

## 12. Team

| Name | Reg. No |
|---|---|
| P. Bujji | 2373A05267 |
| N. Sushma | 2373A05215 |
| N. Umamaheswari | 2373A05208 |
| K. Venkata Teja Reddy | 2373A05210 |
| C. Mahith | 2373A05273 |

**Guide:** Mr. P. Venkateswara Reddy, Associate Professor, Dept. of CSE
**College:** Visvodaya Institute of Technology & Science (Autonomous), Kavali
