# Project structure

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

## Commands (always from the project folder)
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
