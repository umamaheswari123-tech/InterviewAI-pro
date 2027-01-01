# Changelog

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
