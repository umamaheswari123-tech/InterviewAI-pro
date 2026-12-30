# Privacy & Consent Plan - InterviewAI Pro

**Not legal advice.** This is a practical engineering/product plan, written by an AI
assistant, not a lawyer. Before a real public launch - especially one touching camera,
microphone, or resume data - have an actual lawyer review this, particularly the DPDP
Act section below. Treat this document as the starting checklist, not the final word.

---

## 1. What data this app touches

| Data type | Where it's used | Sensitivity |
|---|---|---|
| Resume file (PDF/DOCX/TXT) | Resume Analyzer | Personal (name, education, contact details likely present) |
| Job description text | Resume Analyzer | Not personal |
| Typed interview answers | Mock Interview | Personal (may reveal opinions, experience, personality) |
| **Webcam snapshot** | Integrity Check | **Biometric-adjacent** - a photo of a person's face |
| **Microphone recording** | Voice Input | **Biometric-adjacent** - a voice recording |
| Session scores/history | Progress Dashboard | Personal (performance data) |

The two in **bold** carry the most weight - a face photo and a voice recording are a
different category of sensitive data than typed text, even briefly processed.

## 2. Core design principle already in the current build

**Camera and microphone data are processed and immediately discarded - never written
to disk, never added to `progress_history.json`, never logged.** Only derived, non-biometric
outputs are kept:
- From the camera snapshot: just a face **count** (an integer) and a pass/warn/fail status
- From the microphone recording: just the **transcribed text**, after which the audio
  bytes are not persisted anywhere

This is a genuinely strong starting position - **keep it this way**. The single biggest
privacy risk in a proctoring-adjacent feature is accidentally logging or storing raw
images/audio "just in case," which turns a lightweight check into a biometric data
retention liability. Resist that temptation even when it would make debugging easier —
if you need to debug accuracy issues, test with your own consenting team's recordings
locally, not by silently retaining real users' data.

## 3. Consent flow - what's needed before camera/mic ever activates

A toggle buried in an expander (the current state) is not real consent. Before the
camera or microphone can be used by a real candidate, add an explicit, unavoidable
consent step:

1. **A dedicated consent screen** (first thing shown before Mock Interview starts, not
   an optional expander) that states, in plain language:
   - What will be captured (a snapshot photo / an audio recording)
   - What it's used for (presence check / speech-to-text only)
   - That it is **not stored** - processed and discarded
   - That it's **optional** - the candidate can type instead of using voice, and can
     skip the integrity check entirely
2. **An explicit "I agree" action** (checkbox + button), not a default-on state.
3. **No dark patterns** - don't pre-check the consent box, don't make "decline" harder
   to find than "accept", don't nag repeatedly after a decline.
4. Store the **fact of consent** (yes/no, timestamp) if you need an audit trail - but
   note that even "fact of consent" is personal data under DPDP once you deploy, so
   apply the same minimization thinking to it.

Section 5 below has a drop-in Streamlit implementation of this.

## 4. Data minimization & retention checklist

- [ ] Camera/mic raw data: never written to disk - confirmed current behavior, keep enforcing it in code review for any future change
- [ ] Resumes: if you add resume *storage* later (e.g. for a recruiter-facing version), define a retention period and a deletion mechanism - don't keep indefinitely by default
- [ ] Session history (`progress_history.json` today, a real DB later): give users a visible "delete my data" action (the current "Clear History" button is a start - extend it to a real account-scoped delete once there's auth)
- [ ] Don't log request bodies containing resume text, answers, or transcripts in server/application logs
- [ ] If you add analytics (e.g. usage tracking), don't attach it to personally identifying fields without separate, specific consent

## 5. Drop-in consent gate (Streamlit)

Add this near the top of the Mock Interview page, **before** the `st.camera_input` /
`st.audio_input` widgets are reachable:

```python
if "consent_given" not in st.session_state:
    st.session_state.consent_given = False

if not st.session_state.consent_given:
    st.warning("### Before you start: camera & microphone consent")
    st.write(
        "This mock interview can optionally use your **camera** (a single snapshot, "
        "to check you're visible) and **microphone** (to transcribe spoken answers). "
        "Both are **fully optional** - you can type your answers and skip the camera "
        "check entirely.\\n\\n"
        "**What happens to this data:** snapshots and audio recordings are processed "
        "immediately and are never saved to disk or added to your history - only the "
        "result (a face count, or a transcribed text) is kept, and only if you choose "
        "to use these features."
    )
    agree = st.checkbox("I understand and agree to these terms (or I'll use typing only, which needs no agreement)")
    if st.button("Continue", disabled=not agree):
        st.session_state.consent_given = True
        st.rerun()
    st.stop()  # don't render the rest of the Mock Interview page until this gate is passed
```

This keeps the app usable for someone who declines - they just won't see the camera/mic
widgets lower down (you'd additionally gate those two specific widgets, not just the page,
if you want typing-only users to never even see a consent screen - see Section 6).

## 6. A better long-term shape: make consent per-feature, not per-page

Section 5's page-level gate is the fastest fix. A more respectful version asks
per-feature, only when the candidate actually tries to use that feature (clicks the
voice-answer expander, or opens the integrity-check expander) - so someone who's happy
typing never sees a consent prompt at all. Worth upgrading to once the basic gate is in.

## 7. Legal context - DPDP Act, 2023 (India)

India's **Digital Personal Data Protection Act, 2023** is the relevant law. Current
status, as of this writing:
- The Act + its 2025 Rules were notified on **13 November 2025**.
- Implementation is **phased**: foundational provisions took effect immediately; the Act's
  general applicability provisions take effect **~12 November 2026**; the core
  consent/notice/breach-related obligations (the parts that matter most for this app)
  come fully into force **14 May 2027**.
- Practically: you're building *ahead* of the compliance deadline right now, which is the
  right time to build these habits - not after the deadline forces it.
- A face photo and a voice recording are personal data under the Act's broad definition;
  even if "fully substantive" obligations aren't legally binding yet, treating this data
  with real care now avoids both ethical problems today and a scramble before May 2027.
- **Get real legal review before a public launch that handles real users' camera/mic data
  at scale** - this document is a starting checklist, not a compliance certificate.

## 8. Pre-launch checklist (quick reference)

- [ ] Consent gate implemented and tested (Section 5/6)
- [ ] Verified (by code review, not just assumption) that no camera/audio bytes are
      written to disk or logs anywhere in the request path
- [ ] A visible, working "delete my data" action
- [ ] A short, plain-language privacy notice linked from the app's home page (can be a
      condensed version of this document)
- [ ] Decided and documented: who can see session results if you add multi-user accounts
      later (just the candidate? also an admin/recruiter view? - say so explicitly)
- [ ] Legal review completed, if launching beyond a personal/academic demo


## Addendum: continuous integrity monitoring (final version)
- Monitoring is **opt-in per interview** (explicit consent checkbox) and the interview works without it.
- Camera frames (320 px JPEG, every 5 s) are sent to the server, decoded in memory and discarded; only flags such as "no_face" with a timestamp are kept, inside the session summary.
- Browser events (tab switch, window focus loss, full-screen exit, paste, copy) are recorded as event types with timestamps only; **the pasted or copied content is never read or stored**.
- The user can delete their sessions (and so the integrity data) with "delete my history" / "delete my account".
- The integrity report is shown to the user themselves; it is practice feedback. If an institution ever uses it for decisions, a human review step and legal review are required.


## Data stored by later versions (kept up to date)
| Data | Why | Who can see it | How to delete |
|---|---|---|---|
| Resume analyses: score, grade, target, skills found, education / organisation names found, the analysis result and up to 6 short weak lines picked from the resume for the PDF report (NOT the resume file and NOT the extracted resume text) | Progress over time, PDF report | The student only | Dashboard > Delete my history, or delete the account |
| Revision queue: question ids, due dates, last score | Spaced revision | The student only | Delete my history / account |
| Placement simulation results (round scores) | Readiness score | The student only | Delete my history / account |
| Recovery code: only a salted hash is stored | Reset a forgotten password without e-mail | Nobody (a hash) | A new code replaces it; account deletion removes it |
| Token version number | Signs out old sessions after a password change | Nobody | Account deletion |
| Server log `backend/data/app.log` (errors and warnings with a reference code; no passwords, no answers) | Debugging | Whoever runs the server | Delete the file |

**Faculty view.** Accounts with the *faculty* role (and administrators) can see, for every student: username, number of interviews and aptitude tests, average interview score, latest resume score, readiness score and last-active date. They cannot see answers, resume text, e-mail addresses or recordings. Students are told this on the registration form.

**Optional services.** The AI coach is off unless the server owner sets `ANTHROPIC_API_KEY`; text is sent only when the student presses its button. "Dictate (browser)" sends audio to the browser vendor's speech service; the default recorder stays offline. Camera frames are analysed in memory and never stored.
