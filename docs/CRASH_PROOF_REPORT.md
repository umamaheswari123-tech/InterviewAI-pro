# Crash-proofing report

Every risk below was tried with real bad input (`backend/tests/test_robustness.py`, 73 checks). Rule used everywhere: a feature either works or shows a short, readable message. It never stops the app.

| # | Risk | Severity | What happened before | Fix (file) |
|---|---|---|---|---|
| 1 | Corrupt / fake PDF or DOCX uploaded | High | Raw `PdfminerException` / `BadZipFile` (API returned 500) | Wrapped in a friendly message (`resume_parser.py`) |
| 2 | Huge resume (20 MB text took 54 s, 1.3 GB RAM) | High | App froze, memory spike | 6 MB file limit, first 15 PDF pages, 60,000 characters, 20,000-character job description (`resume_parser.py`, `services.py`, `config.toml`) |
| 3 | Camera image: truncated, empty, or 12000x12000 pixels | High | `cv2.error`, or about 430 MB RAM to decode | Header size check with Pillow before decoding, frames shrunk to 640 px, errors become messages (`proctor.py`) |
| 4 | Garbage or 3-hour audio, wrong WAV header | Medium | Large allocation / raw errors | 5 minute limit checked from the header, invalid header refused (`speech_analysis.py`) |
| 5 | Broken audio summary passed to scoring | Medium | `KeyError: duration_s` | Broken summary is ignored (`interview_engine.py`) |
| 6 | Bad numbers in integrity events | Medium | `TypeError` | Values converted safely (`proctor.py`) |
| 7 | Damaged SQLite file | High | Whole app dead at start | File is kept as `*.corrupt-<time>` and a new database is created (`db.py`) |
| 8 | Two users writing at once ("database is locked") | High | Possible error | WAL mode and 30 second busy timeout; 8 threads x 30 writes tested (`db.py`) |
| 9 | Project folder read-only on a server | Medium | Crash at import | Falls back to the temp folder (`db.py`) |
| 10 | Double click on Submit | Medium | Same interview saved twice | Second click is ignored (`frontend/streamlit/app.py`) |
| 11 | Unexpected error inside the API | Medium | Stack trace to the visitor | Logged on the server, visitor gets a short message (`backend/api/main.py`) |
| 12 | Python traceback shown in the Streamlit page | Low | Looks unprofessional, leaks paths | `showErrorDetails = "none"` (`.streamlit/config.toml`) |
| 13 | 20,000+ character answers, 50+ answers | Low | Slow scoring | Limits in the API and scoring (`backend/api/main.py`, `interview_engine.py`) |
| 14 | OpenCV 5.x installed by pip | High | Camera features silently off | `opencv-python-headless<5`, tests fail loudly (`requirements.txt`) |
| 15 | Windows text encoding (cp1252) | High on Windows | Crash when reading text or printing | UTF-8 everywhere, tested with a non-UTF-8 locale |
| 16 | Newer Python than the libraries support | High | Build fails on deploy | Python 3.11 pinned (`.python-version`, `runtime.txt`, `render.yaml`) |
| 17 | Hard-coded secrets | Checked | None found | `JWT_SECRET`, `DATABASE_URL`, `ADMIN_USERNAME` come from environment / Streamlit secrets |

| 18 | Failed submit in the React app lost the camera report (the retry sent "not monitored") | Medium | Integrity data was gone after one network error | Report is kept and re-sent on retry; regression test added (`Interview.jsx`) |
| 19 | Very long email, role or category values on PostgreSQL / MySQL | Medium | `value too long` database error (SQLite accepts it, so it was hidden) | Length limits in the API models, the Streamlit inputs and the registration rules (`backend/api/main.py`, `frontend/streamlit/app.py`, `auth.py`) |
| 20 | Pillow 12.x has published security advisories | Medium | pip-audit lists them; Pillow reads every uploaded camera image header | `pillow>=13` on Python 3.11+ (`requirements.txt`); pip-audit reports no known vulnerabilities |
| 21 | Python 3.10 could not install the pinned versions | Medium | Dependency conflict | Version markers in `requirements.txt`; suite passes on 3.10, 3.11, 3.12, 3.13 |

| 22 | Coding round: CPU limit and wall-clock limit raced on a loaded machine, so an infinite loop sometimes got a different error message | Low | Flaky test, confusing message | CPU limit is now 2 s above the wall-clock limit; SIGXCPU is also reported as a time limit (`coding.py`); tested with 6 busy processes running |
| 23 | Hostile values for the new features (NaN, 100,000 camera samples, 401 samples, negative delays, 20,000-character answers, answers beyond the total) | Medium | Possible crash or slow request | Validation in the API models and defensive code in `body_language.py` and `services.py`; covered by `test_robustness.py` |

Already safe before this round (checked, not changed): empty answers, TF-IDF empty vocabulary, PDF with Telugu, emoji or `<b>` text, camera denied or missing (monitoring switches off with a message), speech engine not installed (typing is used), scanned PDF (message asks for a text PDF).

## Measured resource use (Linux, Python 3.11)
- FastAPI app after 30 camera frames and one interview: about 270 MB.
- Streamlit server idle: about 60 MB; a running session adds the same libraries, so plan for 250-350 MB.
- Free hosting limits are 512 MB (Render) and about 1 GB (Streamlit Cloud). Run one app per service, not both in the same one.

## Checks that found nothing wrong
- Static analysis (ruff): no undefined names or unused variables; only style notes and unused imports.
- Every Streamlit page and every button, for an admin and a normal user: 0 exceptions.
- No API route is reachable without a token (except register, login, health). A second user gets 404 for another user's session PDF and sees none of their data.
- Hostile usernames (SQL, HTML, emoji, 10,000 characters) are refused; 7 wrong passwords lock the account.

## What cannot be guaranteed
- A hosting provider restarting or sleeping the app.
- SQLite on a free host loses data on redeploy: use PostgreSQL (`DATABASE_URL`).
- Browser camera and microphone behaviour on different devices (the app shows a message and carries on without them).
- Nothing was run on a real Windows machine by us; push to GitHub and read the Windows result in the Actions tab.


## Stress and hostile-input results (latest round)
| Test | Result |
|---|---|
| Text analysis on 10 pathological inputs (200k digits, dashes, dots, tabs, 50k bullets, phone-like and e-mail-like lines, unicode soup) | 3 regular expressions froze for 10+ s: **fixed** (bounded, linear-time); all inputs now finish in under 1 s |
| 5 MB resume made of digits or bullets | refused or analysed in under 1 s |
| Image bomb (16000 x 16000 PNG, 700 KB on disk), random image bytes, 12 MB junk | clean 400 / 413 |
| Junk audio, lying WAV header, empty and 9 MB audio | clean 200 with message / 400 / 413 |
| Fuzz: 650 hostile requests (wrong types, huge numbers, SQL / script strings, negative ids) over every endpoint | 1 crash found (binary CSV import): **fixed**; no other server error |
| 24 users (register, interviews, aptitude, resume, dashboards) at the same moment on SQLite | 0 failures, no "database is locked" |
| Python 3.10 / 3.13 | all code compiles; full suite on 3.11 and 3.12 passes |
| Clean install with `requirements.txt` only (no voice packages) | full suite passes; voice features report "not available" |

Also tested on **PostgreSQL 16** and **MariaDB 10.11**: tables, upgrade of an old schema, 12 simultaneous users, full API and integration tests: all pass. Accessibility: axe-core, 0 violations on 11 screens.

Not tested: Windows itself, load above a few dozen simultaneous users, a hosted database service (Neon, Supabase, Render Postgres) over the internet.
