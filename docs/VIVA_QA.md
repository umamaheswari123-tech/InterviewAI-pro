# Viva preparation - InterviewAI Pro (answers)

**1. What problem does it solve?**
Placement preparation is fragmented: resume checkers, interview practice and aptitude practice are separate tools, and most give one opaque score. InterviewAI Pro connects them and explains every score.

**2. How does the resume feed the interview?**
The Resume Analyzer extracts skills and compares them with a job description. Matched skills (weight 1) and missing skills (weight 2) are stored for the session. In Mock Interview, "Target my resume analysis" ranks the question pool by how many of those skills each question mentions, so gaps are tested first.

**3. How is an answer scored?**
Four parts: relevance (TF-IDF cosine similarity to the model answer), keyword/concept coverage, confidence proxy (filler words, hedging, length, examples) and clarity (Flesch reading ease). Each can be traced to words or numbers in the answer.

**4. Why TF-IDF by default, and are Sentence Transformers used (the abstract mentions them)?**
TF-IDF is the default for explainability, speed and offline use; every score traces to specific words. Its weakness is paraphrases that use different words. Sentence Transformers are implemented as an optional mode (`SEMANTIC_SCORING=on`, model all-MiniLM-L6-v2, needs a one-time download). Be upfront: we tested this mode only with an injected stand-in model, not the real downloaded model.

**5. Is this really "AI/ML"?**
TF-IDF vectorisation and cosine similarity (scikit-learn) are classical ML/NLP techniques; skill extraction uses a taxonomy; spaCy detects entities. We did not train a deep model inside the app. A separate Colab notebook explores a trained suspicious-activity classifier (state its status honestly: optional, not wired into the app).

**6. Streamlit or React (the abstract lists React)?**
Both exist. Streamlit (`frontend/streamlit/app.py`) is the main app. A FastAPI backend (`backend/api/main.py`, JWT login) with a React front end (`frontend/web/`, prebuilt in `frontend/web/dist`) uses the same database and scoring code. Be upfront: the React app was tested with automated jsdom tests and with a real HTTP run against the real FastAPI server, but camera, microphone and audio recording in React were not tested in a real browser.

**7. How do you store data? Is it secure?**
SQLAlchemy with SQLite by default; PostgreSQL/MySQL by changing one connection string. Passwords are salted and hashed (PBKDF2-SHA256, 200,000 iterations), never stored in plain text. Each user sees only their own data, and can delete their history or account.

**8. What does the admin do?**
Adds/deactivates/deletes interview questions, promotes/demotes/deletes users, manages job categories (templates for the resume analyzer) and views system statistics. The first registered account becomes admin.

**9. What does the integrity monitoring actually do?**
With consent, the React app sends a small camera frame every 5 seconds; the server runs OpenCV Haar cascades (frontal + profile face) and flags no face, 2+ faces, head turned away, head low in frame, far from camera or off-centre. The browser also logs tab switches, window focus loss, leaving full screen, paste and copy. Events within 10 s of the same type are merged into one incident; each incident type deducts points (capped), giving an integrity score, a risk level and a timeline in the results and PDF. Streamlit does the same per question with checkpoint photos. Limits to state plainly: it cannot see phones, second screens, earpieces or gaze direction; Haar cascades can give false alarms (glasses, lighting, angle); the result is an indicator for a human reviewer, not proof of cheating. Frames are analysed in memory and never stored.

**10. How accurate is voice input?**
PocketSphinx works fully offline but is moderately accurate, especially on technical words, so the transcript is always an editable draft. A local Whisper model is future scope.

**11. How is the coding round graded, and is it safe?**
Your function runs against test cases in a separate Python process with a 5-second limit, blocked imports/calls (os, subprocess, eval, open...) and memory limits on Linux/macOS. It is fine for a local demo, but not a hardened sandbox; for public deployment code execution should be disabled (CODE_EXEC=off) or moved into a container.

**12. How do you handle privacy (camera/mic)?**
Per-feature explicit consent, data processed and discarded (only a face count or transcribed text is kept). See PRIVACY_PLAN.md and the DPDP Act notes. Not legal advice.

**13. How did you test it?**
Twelve test files run by `python backend/tests/run_all.py`: test_modules.py (89 checks), test_v5.py (60), test_proctor.py (21), test_content.py (965), test_paper_features.py (87), test_robustness.py (93), test_api.py (89), test_integration.py (380, includes an import audit, real Streamlit flows and a real server boot), test_roles_auth.py (22) test_resume_score.py (59) and test_features.py (100) and test_chaos.py (75: hostile input, junk files, 12 simultaneous users); React has its own vitest tests (51) and `e2e/` has a real-Chrome smoke test. Say plainly what is not tested: camera/microphone/recording in a real browser, the real Sentence-Transformers model, and (unless you ran it yourself) databases other than SQLite. We ran the database tests on real PostgreSQL 16 and MariaDB 10.11.

**14. Limitations?**
Question bank is small (101 built-in questions, 60 aptitude MCQs, 16 coding problems, plus admin-added questions; the model answers were written by the team and should be reviewed); scores are proxies, not a human interviewer's judgment; the confidence score is text-based; integrity check is basic; coding round is Python only.

**15. Future scope?**
Verifying the real sentence-transformer model, camera/mic testing in real browsers, real-time proctoring with landmark models, local Whisper, containerised code sandbox, larger question bank with LLM-assisted generation.

**16. Which promised features are implemented?**
See the "Promised vs Implemented" table in README.md. Everything in the form and the abstract has a working module; the points to state honestly are listed in Section 6 of the README.

**17. How does the adaptive interview decide the next question?**
Each candidate has an ability value between -2 and +2, and each question has a difficulty (easy -1, medium 0, hard +1). After an answer, ability moves by K times (score/100 minus the expected score), the same idea as an Elo rating. K depends on the learning pace the user chose (gentle 0.4, standard 0.6, fast 0.85). The next question is the unused one whose difficulty is closest to the ability, with a small bonus for skills the candidate just missed and for the target company's focus skills. A strong candidate also gets a behavioral question. This is a rule-based rating, not a trained model, and we say so.

**18. How is body language measured, and how reliable is it?**
Every 5 seconds a camera frame is analysed with OpenCV Haar cascades. We keep the face position, size, whether the face is front-facing and whether a smile was detected. Screen contact is the share of frames with a front-facing, centred face; posture and movement come from how much the face position changes. It is a proxy for eye contact and posture, not real gaze or emotion recognition, and it can be wrong with glasses, poor light or a bad camera angle.

**19. How do you measure tone of voice?**
We estimate the pitch of the voiced parts with autocorrelation (numpy) and compute how much it varies in semitones. Near zero is monotone. It is approximate and was tested on synthetic and synthesized voices, not on a large set of real speakers.

**20. The paper mentions supervised learning. What did you do?**
We trained a logistic-regression answer-quality model (`backend/tools/train_quality_model.py`). Strong examples are the model answers; weak examples are answers to other questions, very short, vague or hedging answers. We cross-validated it with folds grouped by question, so no question is in both training and test. The score is near 100% because those cases are easy to separate and the labels come from our own bank; it does not prove it grades real answers like a human. It is shown as a second opinion and can be retrained when the question bank grows. For real validation we would need answers graded by interviewers (see the pilot template).

**21. How are behavioral answers and emotional intelligence assessed?**
Behavioral answers are checked for the four STAR parts (Situation, Task, Action, Result) using cue phrases, and for self-awareness, empathy and teamwork cues. The feedback names the missing STAR parts. These are word-list checks, so they give practice hints and can be fooled by an answer that uses the right words without meaning them.

**22. Where does the company information come from?**
Four general company types, and TCS, Infosys, Wipro, Cognizant and Accenture. The named-company text was summarised in December 2026 from public preparation guides and candidate-reported experiences; each profile lists its sources and says it is not an official document, because hiring processes change by year and drive.

**23. What does the paper claim that you did not implement?**
Real gaze and emotion recognition, nervous tic detection, and a supervised model trained on human-graded data. See BASE_PAPER_MAPPING.md.
