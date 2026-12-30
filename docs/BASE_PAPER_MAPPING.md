# Base paper mapping

Base paper: "AI-Based Interview Preparation Platform", Prashant Bansode and Apurva Jakkan, Journal of Emerging Trends in Electrical Engineering, Vol. 7 Issue 2, May-Aug 2025, HBRP Publication, pp. 33-39.

The paper describes a platform in words. It has no code, no accuracy figures and no data tables. InterviewAI Pro implements each idea it names. The "Scope" column says exactly how far each one goes, so you can answer review questions without overclaiming.

| Paper section | What the paper says | Implemented in InterviewAI Pro | Scope |
|---|---|---|---|
| Abstract, Objective 1 | Role-specific mock interviews that adapt to experience level, industry and job type | Role selection; resume-based question targeting; fresher / experienced level from the resume; starting level from earlier sessions; target company (4 types and 5 named companies) | Company information was summarised from public guides in December 2026, not from official company documents |
| Abstract | Tailored question banks | 101 interview questions (8 roles, technical and behavioral, plus 6 alias roles), 60 aptitude, 16 coding; the admin can add questions | |
| Abstract, Objective 2 | Feedback on verbal communication, body language, tone, content | Content: relevance, keyword coverage, confidence, clarity. Verbal: pace, pauses, volume, pitch variation. Body language: screen contact, posture, movement, smile | Classical OpenCV detectors, not trained deep models; "screen contact" is face direction, not real gaze |
| Abstract, Methodology | Company-specific insights | Profiles for IT services, product, startup, backend/data/AI, and for TCS, Infosys, Wipro, Cognizant, Accenture: rounds, what they look for, preparation tips, source links | Hiring processes change by year and drive; the placement cell's mail wins |
| Introduction | Detect filler words, inconsistent tone, long response delays, nervous tics | Filler words; tone variation from voice pitch; response delay and time per question (pressure mode); restless movement from camera samples | Nervous tics themselves are not detected, only overall movement |
| Objective 3 | Continuous learning, progress tracking, dynamic learning paths, progressively harder challenges | Dashboard with trends; learning path (level, trend, habits, weakest area, topics, next steps); adaptive interview | |
| Objective 4 | Behavioral and emotional intelligence assessment | Behavioral questions in every role; STAR structure check; self-awareness, empathy and teamwork cues; answer tone (positive / neutral / negative); coherence | Small word lists; sarcasm can fool them |
| Objective 5 | Democratize access, affordable and scalable | Free to run on a laptop, deployable on free hosting, SQLite or PostgreSQL / MySQL | |
| Objective 6 | User-centric adaptability: customise sessions, feedback preferences, learning pace | Role, number of questions, difficulty, target company, pressure timer, camera and voice on or off; saved preferences for feedback detail (concise / detailed), learning pace (gentle / standard / fast) and the time limit | |
| Methodology: System design | Modular architecture, scalable, cloud storage | Separate modules, one service layer for both front ends, SQLAlchemy with PostgreSQL / MySQL | Cloud use depends on you deploying it with a hosted database |
| Methodology: NLP and sentiment | Sentiment, coherence and relevance of responses | Relevance (TF-IDF cosine), optional Sentence Transformers, sentiment, coherence | Sentence Transformers could not be verified with the real model in our test environment |
| Methodology: Voice and speech analytics | Pitch, pace, clarity, tone variation, filler words | All of these (pitch by autocorrelation with numpy) | Pitch is approximate. PocketSphinx transcription is only moderately accurate, so the transcript is editable |
| Methodology: Behavioral and body language | Posture, eye contact, facial expressions, body movement from video | `backend/modules/body_language.py` from camera samples every 5 seconds | Proxies, as above |
| Methodology: AI feedback system | Content quality, verbal, non-verbal, behavioral adaptability | One feedback report with all four, session PDF | |
| Methodology: ML for continuous improvement | Supervised learning refines the analysis over time | (1) A logistic-regression answer-quality model, trained by `backend/tools/train_quality_model.py` and cross-validated by question; it is retrained on the question bank including admin-added questions. (2) The adaptive engine re-estimates each candidate's ability after every answer | The model is trained on labels built from our own bank (weak supervision), so its near-perfect cross-validation score shows the cases are easy to separate, not how a human would grade real answers. It is a second opinion next to the rule-based score |
| Methodology: Real-time adaptive learning | Raise difficulty when the candidate does well, add behavioral questions | Adaptive Interview page (React and Streamlit): harder or easier next question, behavioral question mixed in for strong candidates, reason shown at every step | |
| Methodology: UI / UX | Accessible on phones, tablets and desktops | Responsive React page (CSS breakpoints) and Streamlit | Not tested on real phones in our environment |
| Result | Users improved communication, accuracy and confidence | The dashboard and learning path show each user's trend | The paper gives no numbers. Run your own pilot: see `docs/PILOT_STUDY_TEMPLATE.md` |

## Not implemented (say this openly in the review)
- Real gaze tracking and emotion recognition (needs trained models; we use classical detectors).
- Detection of nervous tics.
- A supervised model trained on human-graded answers (we have no such data; see the pilot template to start collecting it).

## Points to be careful about when you cite this paper
These are facts you can check in the PDF itself:
- The Result section reports "measurable improvement" but gives no figures, sample size or method.
- References 9 (Arm TrustZone) and 10 (Google key attestation) are about hardware security and do not relate to interview preparation.
- The text cites DeVault et al. 2014, Binns et al. 2018 and Kumar & Saini 2020, which are not in the reference list.
- The "Diagram" figure contains garbled words ("Falchal", "Ligin", "Feedhack").
Use the paper as the idea source and for context, and rely on your own tests and results for any claim.
