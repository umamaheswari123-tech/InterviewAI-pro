# Code walkthrough (for the viva)

Read this once and open the files while you do. You should be able to explain each file in two or three sentences.

## Flow in one line
Resume upload -> skills extracted and matched with the job description -> mock interview questions chosen from those skills -> answers scored -> session saved in the database -> dashboard and PDF.

## Backend modules (`backend/modules/`)
| File | What it does | Key idea to explain |
|---|---|---|
| `resume_parser.py` | Reads PDF/DOCX/TXT and finds skills using `backend/data/skill_taxonomy.json` | Taxonomy lookup with word boundaries, so "git" is not found inside "digital" |
| `matcher.py` | Resume vs job description score | 60% skill overlap + 40% TF-IDF cosine similarity |
| `resume_entities.py` | Education, CGPA, organisations | Regex, spaCy only if installed |
| `resume_tips.py` | ATS-style tips | Simple rules: contact info, sections, length, numbers, action verbs |
| `resume_link.py`, `services.py` | Choose interview questions from matched/missing skills; shared logic for both front ends | One service layer, two UIs |
| `interview_engine.py` | Picks questions and scores answers | Relevance (TF-IDF vs model answer), keyword coverage, confidence (hedge words), clarity (readability) |
| `semantic.py` | Optional Sentence Transformers scoring | Off by default (`SEMANTIC_SCORING=on`), needs a model download |
| `speech_analysis.py` | Pace, pauses, volume from audio | numpy on the WAV samples |
| `voice_input.py` | Offline speech to text | PocketSphinx, optional |
| `adaptive.py` | Adaptive question choice, learning pace and the learning path | Ability rating updated after each answer (Elo style), next question closest to ability |
| `nlp_insights.py` | Answer tone, coherence, filler words, STAR and emotional-intelligence cues | Small word lists and sentence overlap, fully explainable |
| `body_language.py` | Non-verbal report from camera samples | Screen contact, posture, movement, smile from face position over time |
| `company_profiles.py` | Company types and five named companies | General profiles plus sourced notes; focus skills nudge question selection |
| `quality_model.py`, `backend/tools/train_quality_model.py` | Supervised answer-quality model | Logistic regression on 8 features, trained with weak labels, stored as JSON |
| `proctor.py` | Camera integrity monitoring | Haar cascades (frontal + profile face); flags no face, 2+ faces, turned, low; `integrity_summary` turns events into score and risk |
| `aptitude.py`, `coding.py` | Aptitude MCQs, coding problems | Code runs in a subprocess with a time limit and blocked imports |
| `auth.py`, `db.py` | Login and storage | PBKDF2 password hashing, lockout after failed logins, SQLAlchemy (SQLite/PostgreSQL/MySQL) |
| `pdf_report.py` | Session and progress PDFs | reportlab, matplotlib charts |
| `resources.py` | Learning links per missing topic | `backend/data/learning_resources.json` |

## Front ends
- `frontend/streamlit/app.py`: Streamlit app (all pages in one file).
- `backend/api/main.py`: FastAPI REST API with JWT login; also serves the built React app.
- `frontend/web/src`: React pages (`pages/`) and components. `components/Proctor.jsx` is the live monitoring hook (frame every 5 s, tab/paste/full-screen events).
- `frontend/web/dist`: the built React site, committed so Node is not needed to run it.

## Tests (`backend/tests/`)
`python backend/tests/run_all.py` runs five Python test files; the React tests run with `cd web && npm install && npm test`.

## Questions you should be ready for
- Why TF-IDF and not a big model? Offline, fast, every score can be explained.
- How is the integrity score calculated? Each incident type has points deducted (capped), same-type events within 10 seconds count as one incident.
- What can the camera check not do? Phones, second screens, gaze; it only gives indicators.
- Where is data stored? In the database, per user; frames are never saved.
