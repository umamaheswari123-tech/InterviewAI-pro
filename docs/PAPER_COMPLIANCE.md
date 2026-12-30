# Paper compliance: promised vs delivered

Source: photos of the handwritten project title form (dated 3-07-2026) and the typed one-page abstract. The two papers do not contradict each other: the form is a short summary and the abstract lists a superset (the abstract says "FastAPI/Flask or Streamlit", so Streamlit is allowed by both).

| # | Promised in the papers | Status | How it was checked | Limits to know |
|---|---|---|---|---|
| 1 | Streamlit / Flask web app | Done with Streamlit (`frontend/streamlit/app.py`) | Streamlit AppTest flows in `test_integration.py` | Flask is not used. FastAPI serves the React app and the API |
| 2 | Python 3.10+, scikit-learn | Done (TF-IDF + cosine similarity) | Full suite passes on Python 3.10, 3.11, 3.12 and 3.13 (Linux) | Python 3.10 gets Pillow 12 (Pillow 13 needs 3.11+); use 3.11 or 3.12 |
| 3 | Login and registration | Done (PBKDF2, lockout, change password, JWT in the API) | `test_v5.py`, `test_api.py`, `test_robustness.py` | |
| 4 | Secure storage of user data | Done (per-user rows in a database) | Two-user isolation tests, 8 threads writing at once | |
| 5 | MySQL / PostgreSQL | Done through one `DATABASE_URL` | Whole DB test set (`test_v5`, `test_api`, `test_integration`) run on real PostgreSQL 16 and MariaDB 10.11 | MariaDB is MySQL compatible; MySQL itself was not installed |
| 6a | Personalised questions from the resume, educational background, skills and preferred role (abstract) | Role = chosen role; skills = matched and missing skills; education = degree, CGPA and years are read, and an experience level (fresher or experienced) is inferred from them and from any "N years of experience" text, which decides whether easier or harder questions come first | `test_content.py` (level rules), `test_api.py` | The level rule is simple (2+ years written in the resume means experienced). Education is not used to pick topics |
| 6 | Resume upload and analysis | Done (PDF, DOCX, TXT; skills; match score; missing skills; ATS-style tips) | `test_modules.py`, `test_proctor.py` (tips), `test_robustness.py` (bad files) | Scanned PDFs have no text and are rejected with a message (no OCR) |
| 7 | spaCy | Done as an optional engine with regex fallback | Run with the real `en_core_web_sm` model | spaCy misses some places and organisations (for example "Kavali"); the regex fallback is used when spaCy is absent |
| 8 | Technical, HR and aptitude questions | 101 interview questions (8 roles, each with a behavioral question, plus 6 alias roles), 60 aptitude MCQs | `test_content.py`: every model answer scores 80+, a vague answer scores 45 or less | Model answers and aptitude items were written by us and by the assistant; the team should read them once |
| 9 | Mock interview with scoring and feedback | Done (relevance, keyword coverage, confidence, clarity) | `test_modules.py`, `test_content.py`, `test_integration.py` | Rule-based scoring, not a language model |
| 10 | Sentence Transformers | Implemented as an optional mode (`SEMANTIC_SCORING=on`) | Tested only with an injected stand-in model | The real model could not be downloaded in our test environment, so it is not verified |
| 11 | Speech and communication analysis | Done: pace, pauses, volume from the audio; offline transcription with PocketSphinx | Analysis tested on generated WAV files; PocketSphinx tested on a synthesized voice | PocketSphinx accuracy is only moderate (it misheard a clear synthetic sentence), so the transcript is editable before submitting |
| 12 | Coding assessments | 16 problems with test cases, time limit, blocked imports | `test_content.py` runs a reference solution for each problem | Not a hardened sandbox: keep `CODE_EXEC=off` on a public site |
| 13 | Dashboards and reports | Done (charts, session PDF, progress PDF) | `test_api.py`, `test_robustness.py` (Telugu, emoji, markup in PDFs) | |
| 14 | Admin module | Done (statistics, questions, users, job categories) | `test_api.py`, `test_integration.py` | |
| 15 | React.js front end | Done, 21 component tests, plus a real HTTP run against the FastAPI server | vitest, `test_api.py` | Camera, microphone and recording were not tested in a real browser by us |
| 15a | Fast response time (form, non-functional) | Measured on the API in our test machine: login about 40 ms, resume analysis about 25 ms, scoring a 3-answer interview about 10 ms, camera frame about 65 ms, PDF about 15 ms. The scoring model is prepared at start-up | Timing script run on Linux, SQLite | Your laptop and the free hosting plans will be slower; the free plan also sleeps when idle |
| 15b | User-friendly, secure user data storage (form, non-functional) | Per-user rows, PBKDF2 passwords, lockout, JWT | tests above | "User-friendly" is a judgement; ask two classmates to try it |
| 15c | Hardware list: webcam and microphone (both papers) | Used for the camera monitoring and the voice answers | | Both are optional in the app: it works without them and shows a message |
| 16 | Integrity / suspicious-activity monitoring (not in either paper, added) | Done: camera frames every 5 s (no face, extra faces, head turned or low), tab switch, paste, full-screen exit, score and report | `test_proctor.py`, `test_api.py`, React tests | Cannot detect phones, second screens or gaze; indicators for a reviewer, not proof |

## Base paper
The journal paper given by the team lead is mapped line by line in `BASE_PAPER_MAPPING.md`.

## Things in the papers that are not code
- Software list: VS Code or PyCharm, Git (the project is a Git-ready folder with CI; you push it).
- Hardware: Core i5 / Ryzen 5, 8 GB RAM, 256 GB SSD, stable internet. The app was measured at about 270 MB for the API server, so 8 GB is plenty.

## Not done
- OCR for scanned resumes.
- Real-model check of Sentence Transformers.
- A test on a real Windows machine and in a real browser (GitHub Actions will run the Python tests on Windows after you push).
