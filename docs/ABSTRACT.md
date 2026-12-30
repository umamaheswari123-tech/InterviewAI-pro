# InterviewAI Pro - Personalized Mock Interviews, Resume Analysis & AI-Powered Practice

**A Major Project Report**

**Team:** P. Bujji, N. Sushma, N. Umamaheswari, K. Venkata Teja Reddy, C. Mahith
**Guide:** Mr. P. Venkateswara Reddy, Associate Professor, Dept. of CSE
**College:** Visvodaya Institute of Technology & Science (Autonomous), Kavali

---

## Abstract

The AI Interview Preparation Platform (InterviewAI Pro) is an intelligent web-based
application designed to help students and job seekers improve their interview skills
through Artificial Intelligence (AI), Machine Learning (ML) and Natural Language
Processing (NLP). The platform provides a personalized interview experience by analyzing
the user's resume, educational background, technical skills and preferred job role, and
uses this information to select technical, HR and aptitude questions that match real
interview scenarios.

The system evaluates user responses, provides instant feedback, assigns performance
scores, and identifies strengths and areas for improvement. Each answer is scored on four
explainable dimensions: semantic relevance (TF-IDF cosine similarity against a model
answer), concept coverage, a confidence proxy (filler-word and hedging detection combined
with length and example usage) and clarity (readability scoring). The platform recommends
learning resources and practice topics for missed concepts and missing skills, supports
voice answers with speech and communication analysis (pace, pauses and volume measured from the
audio) and a webcam presence check, and includes aptitude and coding assessments. Performance is tracked through interactive dashboards, graphical
reports and exportable PDF/CSV reports.

The application consists of separate user and administrator modules. Users register,
upload resumes, attend AI-assisted mock interviews, and monitor their progress, while
administrators manage interview questions, user accounts, job categories and view system
statistics. All user data is stored in a relational database with per-user isolation.
By leveraging classical ML and NLP techniques, the platform delivers a personalized,
explainable and efficient interview preparation experience.

## Keywords
Natural Language Processing, TF-IDF, Resume Screening, Mock Interview, Skill-Gap Analysis,
Explainable AI, Aptitude Assessment, Placement Preparation

## Existing System
Current interview-prep tools and resume screeners operate in isolation, often require paid
APIs or constant internet connectivity, and generally return a single score without
explaining which skills or answer qualities drove that score.

## Proposed System
An integrated pipeline of Resume Analyzer, AI Mock Interview Engine, Aptitude and Coding
rounds, Progress Dashboard and Admin Panel, built on an offline TF-IDF and skill-taxonomy
NLP core, delivering explainable, per-answer feedback and persistent per-user progress.

## Modules
1. **User module** - registration and login (salted PBKDF2 password hashing), per-user history
2. **Resume Analyzer** - PDF/DOCX parsing, skill extraction, resume-JD match score, education/organisation detection (spaCy, with regex fallback)
3. **AI Mock Interview** - technical and HR questions, optionally targeted at skills from the resume analysis; relevance, keyword coverage, confidence and clarity scoring; optional offline voice-to-text and speech/communication analysis (pace, pauses, volume)
4. **Aptitude Round** - quantitative, logical reasoning and verbal ability MCQs, auto-graded
5. **Coding Round** - Python problems graded against test cases
6. **Integrity Monitoring** - offline camera analysis every few seconds (no face, extra faces, head turned/low) plus browser events (tab switch, paste, full-screen exit), producing an integrity score and report; per-question camera checkpoints in the Streamlit app
7. **Progress Dashboard** - score trends, recurring weak concepts, learning resources, PDF/CSV export
8. **Admin Module** - question management, user management, job categories, system statistics

## Technology Stack
Python, Streamlit (main app), FastAPI + React.js (second front end over the same database and
scoring), scikit-learn (TF-IDF, cosine similarity), spaCy and Sentence Transformers (both
optional), OpenCV, SpeechRecognition + PocketSphinx, SQLAlchemy with SQLite (PostgreSQL/MySQL
supported via configuration), JWT authentication for the API, reportlab, pandas, pdfplumber,
python-docx, textstat, Git.

## Additional Capabilities
- **Real-time adaptive learning:** the candidate's level is re-estimated after every answer and the next question becomes harder or easier; behavioral questions are mixed in for strong candidates; the learning pace is a user preference.
- **Non-verbal and voice analysis:** screen contact, posture, movement and smile from camera samples; pace, pauses, volume and pitch variation from audio.
- **Answer analysis:** relevance, coverage, confidence, clarity, tone, coherence, filler words, STAR structure for behavioral answers, and a supervised answer-quality estimate.
- **Company insights** for four company types and five named companies, and a **personal learning path** on the dashboard.

## Implementation Notes
- **Two front ends, one core:** the Streamlit app (`frontend/streamlit/app.py`) and a FastAPI + React web app (`backend/api/`, `frontend/web/`) both use the same database and the same scoring code (`backend/modules/services.py`).
- **Semantic scoring:** TF-IDF with cosine similarity is the default (offline, explainable). Sentence Transformers can be switched on with `SEMANTIC_SCORING=on`; it needs a one-time model download. It has been tested only with an injected stand-in model, not with the real downloaded model.
- **Database:** SQLite is the default; the same code runs on PostgreSQL or MySQL by setting one connection string.
- **Coding round:** runs submitted Python in a restricted subprocess. It is not a hardened sandbox, so it must be disabled (`CODE_EXEC=off`) on a public deployment.

## Conclusion
InterviewAI Pro shows that a carefully designed, explainable NLP pipeline can deliver useful
placement-preparation feedback - resume analysis, interviews, aptitude and coding practice —
in a single personalized, multi-user platform that remains lightweight enough to run
without paid external services.
