# InterviewAI Pro
### Personalized Mock Interviews, Resume Analysis & AI-Powered Practice
**Final Year Major Project - B.Tech CSE**

---

> Folder map: see `docs/PROJECT_STRUCTURE.md`. All reports and guides are in `docs/`.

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
- Easy camera setup in the React app (Turn on camera, live preview, Check my position, clear error help); email is optional and you can log in with username or email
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
- **Not a hardened sandbox** - set `CODE_EXEC=off` for public deployments (see Section 6)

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

## 5. Tech Stack

- **Frontend/App:** Streamlit (main app) and React.js (second front end, prebuilt in `frontend/web/dist`)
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

```bash
cd interviewai-pro
pip install -r requirements.txt
streamlit run frontend/streamlit/app.py
```

**Optional voice answers:** `pip install -r requirements-voice.txt`. This installs
PocketSphinx, a C extension. On Windows it often fails with a CMake/nmake error unless
Microsoft C++ Build Tools are installed. If it fails, skip it: the app works fully
without voice (the voice section just tells the user to type), and every other feature
is unaffected.

Then open the local URL Streamlit prints (usually `http://localhost:8501`).
**Register an account first - the first account becomes the administrator.**

**Web app (FastAPI + React):** `uvicorn api.main:app --app-dir backend --port 8000`, then open `http://localhost:8000`. Interactive API docs at `/docs`. Set `JWT_SECRET` for anything beyond local use. Node is not needed (React is prebuilt); to rebuild: `cd web && npm install && npm run build`.

**Run all tests:** `python backend/tests/run_all.py`

**Optional spaCy:** `pip install -r requirements-nlp.txt && python -m spacy download en_core_web_sm`

**Other database:** set `DATABASE_URL` (env var or `.streamlit/secrets.toml`), e.g. `postgresql://user:pass@host:5432/db`, and `pip install psycopg2-binary`.

**Troubleshooting (Windows):**
- `module 'cv2' has no attribute 'CascadeClassifier'` means OpenCV is installed in a broken or conflicting state (usually several `opencv-*` packages installed together). Fix:
  ```bash
  pip uninstall -y opencv-python opencv-contrib-python opencv-python-headless opencv-contrib-python-headless
  pip install opencv-python-headless
  python -c "import cv2; print(cv2.__version__, hasattr(cv2, 'CascadeClassifier'))"
  ```
  The last line must print a version and `True`. Also make sure no file or folder named `cv2` exists inside the project folder. The app no longer crashes if OpenCV is broken: it hides the camera check and shows a warning, and everything else keeps working.
- `pocketsphinx` fails to build: skip it (see the optional voice note above).

**Verified vs not verified:** all four Python test files pass, and the real FastAPI server was exercised over HTTP (register, login, interview, PDFs, aptitude, coding, resume, dashboard, admin). Not verified: camera, microphone and audio recording in the React app in a real browser, and the real Sentence-Transformers model.

**Browser note:** `st.camera_input` and `st.audio_input` require the browser to grant camera/microphone permission - on first use, your browser will prompt for this.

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

## 10. Changelog

**v2 - Code review fixes:**
- Fixed `keyword_coverage()` false-positive substring matching ("git" matching inside "digital") - switched to word-boundary regex
- Trimmed overly aggressive filler-word list that penalized clean technical answers ("things", "right", "stuff")
- Fixed a Streamlit widget-key collision that could leak a previous session's answers into a new attempt
- Added defensive file-buffer handling and a clear warning for unreadable (scanned) resumes
- Added automated test suite (replacing an ad-hoc manual script)

**v3 - Feature expansion:**
- Added offline integrity check (webcam snapshot, OpenCV Haar cascade face detection)
- Added offline voice-to-text answers (PocketSphinx), with editable transcript
- Added PDF report export per interview session (reportlab)
- Expanded question bank from 21 to 33 questions, added difficulty levels (easy/medium/hard) with a filter
- Replaced the (silently broken) idea of a live JS countdown with an elapsed-time tracker - see Section 6
- Full end-to-end flow re-validated with Streamlit's `AppTest` framework, not just a server-up smoke test

**v4 - Public deployment track:**
- Added a trained "suspicious activity" combiner model as a separate, optional
  upgrade path - a Colab-runnable notebook (`training/`) that combines pretrained
  face detection, geometric head-pose estimation, and pretrained phone detection
  (YOLOv8n) into one classifier trained on the Kaggle OEP dataset. Not required for
  the current app to function - the live app still uses the simpler, already-working
  snapshot face-count check in `backend/modules/proctor.py`
- Added `PRIVACY_PLAN.md` and a real, tested consent gate in `frontend/streamlit/app.py` - camera and
  microphone widgets are now unreachable until the candidate explicitly opts in,
  per feature, with plain-language data-handling disclosure
- Added `DEPLOYMENT.md` for Streamlit Community Cloud, including the data-isolation
  gap that must be fixed before real multi-user public use (see that doc's warning)

**v5 - Matching the submitted project papers:**
- Added registration/login, database storage (SQLAlchemy), per-user data isolation, delete-my-data
- Added Admin Panel (questions, users, job categories, system stats)
- Added Aptitude Round (30 MCQs) and Coding Round (8 Python problems)
- Resume analysis now feeds the Mock Interview (resume-targeted question ranking)
- Added practice topics + learning resources, spaCy-based education detection (optional)
- Dashboard: strengths/weaknesses across all sessions, recurring missed concepts, aptitude & coding history
- Replaced the shared JSON history file (which exposed one user's scores to others) with a per-user database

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

- Make sentence-transformer scoring the default once the real model has been verified (needs a one-time model download)
- Phone / second-screen / gaze detection with pretrained landmark and object models (needs model downloads), and continuous video in the Streamlit app via `streamlit-webrtc`
- Upgrade offline STT to a locally-hosted Whisper model for meaningfully better transcription accuracy
- Verify the optional Sentence-Transformers mode with the real model, and test the React camera/microphone features in real browsers
- Run the coding round inside a container sandbox so it is safe on a public deployment
- Public deployment on a managed PostgreSQL database (needs the privacy review in docs/PRIVACY_PLAN.md)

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


## Changelog: database and accessibility round
- **Real databases:** the new tables, the automatic upgrade of an old schema and 12 simultaneous users were tested on **PostgreSQL 16** and **MariaDB 10.11** (feature, resume, API, chaos and integration tests, plus an old-schema PostgreSQL upgrade). To run them yourself: `set TEST_DATABASE_URL=postgresql+psycopg2://user:pass@host/dbname` (use an EMPTY test database: the tests drop its tables), then `python backend/tests/test_api.py`.
- **Accessibility:** axe-core audit on 11 screens found missing `main` landmarks and heading levels out of order; fixed, now 0 violations (`e2e/` > `npm run a11y`).

## Changelog: hardening round
- **Found and fixed by stress testing:** three regular expressions (phone number, e-mail, numbers) could freeze the server for 10+ seconds on a long line of digits or dots, and a 5 MB resume made the analysis crawl. They are now linear-time, uploaded text is normalised (size cap, line cap, no endless runs), and a regression test (`test_chaos.py`) keeps it that way.
- **CSV import** no longer crashes on binary or NUL-byte files and stops cleanly at 500 rows.
- **Verified:** image bombs (16000 x 16000 PNG), junk audio, 12 MB uploads and a fuzz run of 650 hostile requests over every endpoint give clean 4xx errors, never a crash; 24 users working at the same time on SQLite caused no "database is locked" error; the full suite passes on a clean Python 3.11 install with only `requirements.txt` (no voice packages), and the React app installs, tests and builds from `package-lock.json`.

## Changelog: review round
- **Privacy fix:** the extracted resume text is no longer stored with a saved analysis (only scores, skills and up to 6 short weak lines for the PDF report). The e2e sample resume is now a fictional person.
- **Recovery-code attempts are limited inside the auth code** (8 guesses per account per 15 minutes), so the Streamlit app is protected as well as the API.
- **Error screen:** a crash in one React screen now shows a friendly message with a reload button instead of a white page.
- Removed unused imports and a global variable hack; checked syntax on Python 3.10, 3.11, 3.12 and 3.13 and ran the whole test suite on Python 3.11 and 3.12; `npm audit` found no known vulnerabilities in the production dependencies.

## Changelog: security and teaching round
- **Security:** changing or resetting a password now signs out every old login (token version); security headers incl. a Content-Security-Policy (checked in a real browser: no violations, camera preview still works); rate limits are per account (10 logins a minute, 8 recovery guesses per 15 minutes) with a generous per-address limit because a whole college can share one address; `X-Forwarded-For` is trusted only when `TRUST_PROXY=1` (set in render.yaml); DOCX files that unpack to more than 40 MB are refused.
- **Honest numbers:** interviews submitted with no answers no longer count in readiness or analytics.
- **ATS parse preview:** shows the text the app really extracted, sections and contact details found, layout warnings (two columns are detected from word positions in PDFs) and the target job's skills highlighted.
- **Timed Test:** countdown, question palette, mark for review, optional negative marking, automatic submit when time ends, full review. The "TCS/Infosys/Wipro/Cognizant-style" formats only set question count, time and penalty for practice: they are NOT the official patterns. Placement Simulation rounds are timed too.
- **Faculty role and view:** class progress table, readiness distribution, "needs attention" list, CSV export. Admin > Users > "Make faculty". Progress numbers only.
- **Follow-up questions** after a mock interview for the concepts you missed.
- **Scorer validation kit:** `backend/tools/validation/scorer_validation.py` (sheet for human ratings, Spearman correlation report). Nobody has run it yet: do it with 3 teammates and quote the real number.
- **Browser smoke test** in `e2e/` (real Chrome, fake webcam): see `e2e/README.md`.

## Changelog: advanced features round
- **Account recovery without e-mail:** a one-time recovery code is shown at registration (only its hash is stored); "Forgot password?" resets with it and issues a new code. Admins can create a temporary password for a user. Signed-in users can make a new code from the dashboard.
- **Resume history:** every analysis is saved (newest 40 kept) with the score trend, "+N since last time", and a downloadable PDF report. A bullet coach shows weak lines and the pattern to rewrite them (it never invents facts).
- **Placement readiness** (dashboard): one explainable score from interview practice, resume, aptitude, coding and consistency; parts you have not tried are left out, not counted as zero.
- **Placement Simulation** (React): aptitude, technical and HR rounds in one flow, weighted 25/45/30, skipped rounds not counted as zero.
- **Spaced revision** (React): answers scored below 60 come back after 1, 3, then longer intervals; four good reviews in a row graduate the question.
- **Admin:** CSV import of questions (bad rows are skipped and listed), per-role analytics and hardest questions, temporary password.
- **Voice:** "Read question aloud" (browser text-to-speech, private) and an opt-in "Dictate (browser)" button. Dictation uses the browser's speech service (Google in Chrome), so it is labelled and off until clicked; the offline recorder stays the default.
- **Optional AI coach:** off unless the ANTHROPIC_API_KEY environment variable is set; only the text you submit is sent, only when you press the button. The request code is tested with a mock; it has NOT been tested against the live service.
- **Mobile:** a menu button replaces the long navigation bar on phones. **Telugu hints:** a switch on each page (hints were written by the developer; please proofread).
- **Safety and ops:** in-memory rate limiting (login/register 30 per minute per address, set RATE_LIMIT=off to disable), rotating log file `backend/data/app.log`, every unexpected error shows only a reference code, `.dockerignore`, ruff lint in CI, a warning when running on Render with SQLite.
- Not done: login token still lives in browser storage (HttpOnly cookies would need a larger change); `frontend/streamlit/app.py` is still one large file; Revision and Simulation pages exist only in the React app; rate limiting is per server process.

## Changelog: resume analyzer rebuild
- **Resume score needs no job information.** Upload a resume and get a 0-100 score from 6 explained categories (contact and online presence, sections, skills, content quality, length and readability, education details). Every check says why it matters and how to fix it, like online resume checkers. Job domain, job role and job description are all optional: a pasted description is used first, then the role, then the domain.
- **Why scores were stuck at 33-39:** the old match score added 40% raw TF-IDF cosine, which is only about 10-25% even for a good resume, so scores could not rise. The match is now 80% skill overlap + 20% calibrated text similarity (a cosine of 0.20 counts as a full text match). Soft skills such as communication are listed separately and no longer count as missing technical skills.
- **Catalog:** 71 job roles in 14 domains (new: Embedded & IoT, Networking, Enterprise & ERP, Design & Product, Game Development, Blockchain & Web3), 446 skills in 19 categories. Roles that fit the resume are suggested with their match percentage.
- **PDF fix:** bullets that PDFs export as "(cid:127)" and icon glyphs are cleaned before analysis.
- **Camera / microphone:** browsers allow them only on https:// or localhost. If the page is opened through a network address such as http://10.0.0.5:8501, the app now shows a clear "not secure" warning. Voice answers need `pip install -r requirements-voice.txt`.
- Checked in a real headless Chromium with a fake webcam and microphone (React and Streamlit): registration without email, role picker, camera on, position check, monitoring, voice recording, resume upload with a real PDF.

## Changelog: feedback round (after the first run)
- **Roles:** Resume Analyzer now has 32 job roles in 8 domains (`backend/data/job_roles.json`), searchable, grouped; the skill taxonomy grew to 301 skills in 13 categories (new: Cloud & Infrastructure, Testing & QA, Cyber Security, Mobile Development, Business & Analysis). An old database that still has only the 3 original roles is upgraded automatically; roles an admin added, edited or deleted are never touched.
- **Interview content:** 4 new roles (Java Developer, DevOps Engineer, Software Tester, Cyber Security Analyst, 9 questions each) and 4 frontend questions; 6 alias roles reuse the closest roles' questions. Questions 61 -> 101. The quality model was retrained (its ~100% cross-validation is on synthetic labels).
- **Camera:** React app has a "Turn on camera" card on the Mock and Adaptive setup screens (live preview, Check my position, turn off, clear help for blocked / missing / busy camera / non-secure page); monitoring starts automatically. Streamlit shows the camera section on the setup screen with a test photo.
- **Home:** short welcome, 3-step start guide, feature cards that open pages; long text moved into expanders; navigation grouped as Prepare / Interview / Progress / Admin (React).
- **Login:** email was already optional in the code; it is now labelled clearly, an email can only be used by one account, and you can log in with username OR email.
- Microphone recording is one click (no consent checkbox); pressing Record is the consent.

## Changelog: final version
- Added **continuous integrity monitoring** (camera frames every 5 s, tab switch, paste, full-screen exit), integrity score/risk/timeline, shown in results and in the session PDF (`/api/proctor/frame`, `backend/modules/proctor.py`, `backend/tests/test_proctor.py`).
- Added **resume improvement tips** (ATS-style rule checks) in both front ends.
- **Fixed a real bug:** `pip install -r requirements.txt` installed OpenCV 5.x, which has no `CascadeClassifier`, so every camera feature was silently switched off and the camera tests were silently skipped. OpenCV is now pinned `<5`, and the camera tests fail loudly instead of skipping.
- Bundled a public-domain face photo for tests (`backend/tests/fixtures/face.jpg`) so camera tests do not need extra packages.
- Crash-proofing round: limits on file, image, audio and text size, friendly messages for every bad input, damaged-database recovery, SQLite WAL for several users at once, global API error handler. Details in `CRASH_PROOF_REPORT.md`; checklist in `TEST_CHECKLIST.md`; tests in `backend/tests/test_robustness.py`.
- Content round: interview bank 33 -> 61 questions (16 Python, 15 Data Analyst, 15 ML, 15 Full Stack, each role with a behavioral question), aptitude 30 -> 60, coding 8 -> 16. `backend/tests/test_content.py` checks every model answer, every aptitude item and runs a reference solution for every coding problem.
- Verified the database promise on real PostgreSQL 16 and MariaDB 10.11 (all DB tests pass), added the `pymysql` driver to `requirements.txt`, and verified the spaCy path with the real `en_core_web_sm` model.
- Education/experience personalisation: the resume analysis now infers a fresher or experienced level (shown to the user) and the targeted mock interview orders easier or harder questions first. Scoring is prepared at start-up, so the first answer is no longer slow. `PAPER_COMPLIANCE.md` now maps both signed papers to the code.
- Whole-project review: static analysis, a click-through of every Streamlit page, security checks, dependency audit. Fixed the lost camera report on a failed submit, long values breaking PostgreSQL/MySQL, Pillow security advisories and Python 3.10 installation. Tested on Python 3.10, 3.11, 3.12 and 3.13.

## Changelog: base paper round
- Added the features of the base paper (see `BASE_PAPER_MAPPING.md`): answer tone, coherence, filler words, STAR / emotional-intelligence checks; voice pitch (tone variation); body-language report from camera samples; real-time adaptive interview in React and Streamlit with a learning-pace setting; company insights for 4 company types and 5 named companies with sources; learning path with habits on the dashboard; response delay and pressure timer; saved preferences (feedback detail, learning pace, time limit); a supervised answer-quality model with its training tool (`backend/tools/train_quality_model.py`).
- New tests: `backend/tests/test_paper_features.py`. New data file: `backend/data/haarcascade_smile.xml`, `backend/data/quality_model.json`.
- Fixed a flaky coding-round time limit (the CPU limit and the wall-clock limit raced on a busy machine).

## Phase 1 additions
- **Audit log:** Admin Panel -> Audit log shows role changes, password resets, account deletions and question/category changes (usernames stay in the log after an account is deleted; no passwords or answers are stored).
- **Paging:** `/api/admin/users?page=N` and `/api/admin/questions?page=N` return 25 per page. Without `page` they return the full list, as before.
- **Server install:** `requirements-api.txt` (no Streamlit) is used by Render and Docker. `requirements.txt` installs everything.
- **Scorer validation:** `python backend/tools/validation/scorer_validation.py make`, fill the sheet, then `... report <file.csv>`. No accuracy figure exists until this is done.

## Classes and in-app scorer check (React app)
- **Run on Windows:** double-click `START.bat`.
- **Faculty** (role set in Admin Panel -> Users): Classes -> create a class, share the join code, add assignments, see each student's best score.
- **Students:** Classes -> enter the code. Ticking the review box lets faculty rate their typed answers without seeing names.
- **Scorer check:** two faculty/admin accounts rate the same answers. After 30 answers have two ratings, the page shows rank correlation between scorer and humans. No CSV needed.

## Tools (React app)
- **Voice Interview:** 3 questions read aloud; speak or type answers. Speech typing needs a browser that supports it (e.g. Chrome) and may use the browser's online speech service.
- **Resume Builder:** Word or PDF download from your own text. Draft is saved in the browser.
- **Study Plan:** 14 days from your missed concepts, with calendar (.ics) export.
- **Voice follow-up:** after an answer, one follow-up asks about a missed idea. Both replies are scored together for that question.
- **Question suggestions:** faculty send questions from the Classes page; an admin activates them in Admin Panel -> Questions.
- **Review consent:** unticking it deletes the stored answer text and its ratings.

## Coding Round on a public server
With `CODE_EXEC=off` (Render), Python runs in the student's browser with Pyodide 0.29.4, loaded from cdn.jsdelivr.net. The server never executes submitted code, and no API key is needed. Scores saved this way are computed in the browser and can be faked by a determined user, so treat them as practice scores. With server execution on (local runs), behaviour is unchanged.

## Safety limits
- Requests over 8 MB are refused. Document-building and file-reading routes allow 120 requests a minute per address.
- Render and Docker install the versions in `requirements-lock.txt`, so a new library release cannot change a deploy by surprise.

## Email (forgot password)
Optional. Set `BREVO_API_KEY` and `MAIL_FROM` (a sender verified in Brevo). Without them the app works as before and the recovery code is the way to reset. Email addresses are not verified at registration.
