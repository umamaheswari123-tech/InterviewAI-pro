import { useEffect, useRef, useState } from 'react'
import { api, downloadPdf } from '../api'
import { Alert, Expander, Metric, Resources } from '../components/ui'
import { Dictate, SpeakButton, VoiceRecorder } from '../components/Media'
import { CompanyInsights, CompanySelect } from './Adaptive'
import { trimFeedback, usePreferences } from '../components/Prefs'
import { BodyLanguageReport, CameraSetup, IntegrityReport, ProctorPanel, useProctor } from '../components/Proctor'

export default function Interview({ resumeCtx, presetRole = '' }) {
  const [roles, setRoles] = useState([])
  const [caps, setCaps] = useState({ camera_check: false, voice_transcription: false })
  const [cfg, setCfg] = useState({
    role: '',
    category: 'all',
    difficulty: 'all',
    num: 3,
    useResume: false,
    company: '',
  })
  const [types, setTypes] = useState([])
  const [prefs] = usePreferences()
  const proctor = useProctor()
  const integrityRef = useRef(null) // kept so a failed submit can be retried without losing the camera report
  const [session, setSession] = useState(null) // {role, questions, targeted}
  const [answers, setAnswers] = useState({}) // id -> text
  const [speech, setSpeech] = useState({}) // id -> audio metrics
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api
      .roles()
      .then((r) => {
        setRoles(r)
        setCfg((c) => ({ ...c, role: c.role || (r.includes(presetRole) ? presetRole : r[0]) || '' }))
      })
      .catch((e) => setError(e.message))
    api
      .capabilities()
      .then(setCaps)
      .catch(() => {})
    api
      .companyTypes()
      .then(setTypes)
      .catch(() => {})
  }, [])

  async function start() {
    setError('')
    setResult(null)
    setBusy(true)
    try {
      const res = await api.startInterview({
        role: cfg.role,
        category: cfg.category,
        difficulty: cfg.difficulty,
        num_questions: Number(cfg.num),
        use_resume: cfg.useResume && resumeCtx.analyzed,
        matched_skills: resumeCtx.matched,
        missing_skills: resumeCtx.missing,
        level: resumeCtx.level || '',
        company_type: cfg.company,
      })
      integrityRef.current = null
      if (proctor.cameraOn) proctor.begin()
      setSession(res)
      setAnswers({})
      setSpeech({})
    } catch (e) {
      setError(e.message)
      setSession(null)
    } finally {
      setBusy(false)
    }
  }

  async function submit() {
    setError('')
    setBusy(true)
    try {
      if (!integrityRef.current) integrityRef.current = proctor.stop()
      const integrity = integrityRef.current
      const res = await api.submitInterview({
        role: session.role,
        missing_skills: resumeCtx.missing,
        integrity,
        answers: session.questions.map((q) => ({
          id: q.id,
          answer: answers[q.id] || '',
          speech: speech[q.id] && !speech[q.id].silent ? speech[q.id] : null,
        })),
      })
      setResult(res)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const onVoice = (qid) => (res) => {
    if (res.text) setAnswers((a) => ({ ...a, [qid]: res.text }))
    if (res.speech) setSpeech((s) => ({ ...s, [qid]: res.speech }))
  }

  return (
    <section>
      <h2>🎤 AI Mock Interview</h2>
      <div className="card grid4">
        <label>
          Target role
          <select value={cfg.role} onChange={(e) => setCfg({ ...cfg, role: e.target.value })} aria-label="Target role">
            {roles.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </label>
        <label>
          Question type
          <select
            value={cfg.category}
            onChange={(e) => setCfg({ ...cfg, category: e.target.value })}
            aria-label="Question type"
          >
            <option>all</option>
            <option>technical</option>
            <option>behavioral</option>
          </select>
        </label>
        <label>
          Difficulty
          <select
            value={cfg.difficulty}
            onChange={(e) => setCfg({ ...cfg, difficulty: e.target.value })}
            aria-label="Difficulty"
          >
            <option>all</option>
            <option>easy</option>
            <option>medium</option>
            <option>hard</option>
          </select>
        </label>
        <label>
          Questions: {cfg.num}
          <input
            type="range"
            min="2"
            max="6"
            value={cfg.num}
            onChange={(e) => setCfg({ ...cfg, num: e.target.value })}
            aria-label="Number of questions"
          />
        </label>
      </div>
      <label className="inline">
        <input
          type="checkbox"
          disabled={!resumeCtx.analyzed}
          checked={cfg.useResume && resumeCtx.analyzed}
          onChange={(e) => setCfg({ ...cfg, useResume: e.target.checked })}
        />
        🎯 Target my resume analysis {resumeCtx.analyzed ? '' : '(run the Resume Analyzer first)'}
      </label>
      <CompanySelect value={cfg.company} onChange={(v) => setCfg({ ...cfg, company: v })} types={types} />
      <CompanyInsights type={cfg.company} types={types} />
      {!session || result ? <CameraSetup proctor={proctor} available={caps.camera_check} /> : null}
      <div>
        <button className="primary" onClick={start} disabled={busy || !cfg.role}>
          🔄 Start New Mock Interview
        </button>
      </div>
      <Alert>{error}</Alert>

      {session && !result ? (
        <div>
          {session.targeted ? (
            <Alert kind="success">
              🎯 {session.targeted} of {session.questions.length} questions were selected from your resume-vs-JD skills.
            </Alert>
          ) : null}
          <ProctorPanel proctor={proctor} />
          <h3>Role: {session.role}</h3>
          {session.source_note ? <p className="muted small">{session.source_note}</p> : null}
          {!proctor.active ? (
            <p className="muted small">📷 Camera is off, so this practice runs without monitoring.</p>
          ) : null}
          {session.questions.map((q, i) => (
            <div className="card" key={q.id}>
              <p>
                <strong>
                  Q{i + 1}. [{q.type} · {q.difficulty}] {q.question}
                </strong>
              </p>
              <SpeakButton text={q.question} />
              <VoiceRecorder available={caps.voice_transcription} onResult={onVoice(q.id)} />
              <Dictate onText={(t) => setAnswers((a) => ({ ...a, [q.id]: ((a[q.id] || '') + ' ' + t).trim() }))} />
              {speech[q.id] && !speech[q.id].silent ? (
                <p className="muted small">
                  🎙️ Voice recorded — {speech[q.id].duration_s}s, {speech[q.id].pause_count} pause(s). Review the text
                  below before submitting.
                </p>
              ) : null}
              <textarea
                rows={5}
                aria-label={`Your answer to Q${i + 1}`}
                placeholder="Type your answer…"
                value={answers[q.id] || ''}
                onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
              />
            </div>
          ))}
          <button className="primary" onClick={submit} disabled={busy}>
            {busy ? 'Evaluating…' : '✅ Submit All Answers for Evaluation'}
          </button>
        </div>
      ) : null}

      {result ? (
        <div className="results">
          <h3>📋 Results</h3>
          <div className="metrics">
            <Metric label="Overall Score" value={`${result.summary.avg_overall_score}%`} />
            <Metric label="Relevance" value={`${result.summary.avg_relevance}%`} />
            <Metric label="Confidence" value={`${result.summary.avg_confidence}%`} />
            <Metric label="Clarity" value={`${result.summary.avg_clarity}%`} />
            {'avg_communication' in result.summary ? (
              <Metric label="Communication (voice)" value={`${result.summary.avg_communication}%`} />
            ) : null}
          </div>
          {result.evaluations.map((ev, i) => (
            <Expander key={i} title={`Q${i + 1}: ${ev.question} — Score: ${ev.overall_score}%`}>
              <p>
                Relevance {ev.relevance_score}% · Keyword coverage {ev.keyword_coverage}% · Confidence{' '}
                {ev.confidence_score}% · Clarity {ev.clarity_score}%
              </p>
              {ev.speech ? (
                <p>
                  🎙️ Communication {ev.communication_score}% — {ev.speech.wpm} words/min ({ev.speech.pace_label}),{' '}
                  {ev.speech.pause_count} pause(s), longest {ev.speech.longest_pause_s}s
                </p>
              ) : null}
              {ev.matched_keywords.length ? <p>✅ Covered: {ev.matched_keywords.join(', ')}</p> : null}
              {ev.missed_keywords.length ? <p>❌ Missed: {ev.missed_keywords.join(', ')}</p> : null}
              {ev.missed_keywords.length ? (
                <div className="small" data-testid="follow-ups">
                  <strong>🎤 Follow-up questions an interviewer might ask:</strong>
                  <ul>
                    {ev.missed_keywords.slice(0, 2).map((k) => (
                      <li key={k}>You did not mention “{k}”. What is it, and how does it relate to this question?</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {ev.insights ? (
                <p className="muted small">
                  🧠 Tone: {ev.insights.sentiment.label} · Coherence: {ev.insights.coherence.label}
                  {ev.insights.star ? ` · STAR: ${ev.insights.star.label}` : ''}
                  {ev.insights.fillers.total ? ` · Fillers: ${ev.insights.fillers.total}` : ''}
                  {ev.speech && ev.speech.tone_label && ev.speech.tone_label !== 'not measured'
                    ? ` · Voice tone: ${ev.speech.tone_label}`
                    : ''}
                  {ev.ml_quality
                    ? ` · ML quality estimate: ${ev.ml_quality.label} (${ev.ml_quality.probability}%)`
                    : ''}
                </p>
              ) : null}
              <ul>
                {trimFeedback(ev.feedback, prefs).map((f, k) => (
                  <li key={k}>{f}</li>
                ))}
              </ul>
              <Expander title="💡 See a model answer">
                <p>{result.model_answers[session.questions[i].id]}</p>
              </Expander>
            </Expander>
          ))}
          {result.practice_topics.length ? (
            <div>
              <h4>📚 Practice topics &amp; learning resources</h4>
              <Resources items={result.practice_topics} />
            </div>
          ) : null}
          <IntegrityReport integrity={result.summary.integrity} />
          <BodyLanguageReport report={result.summary.body_language} />
          <Alert kind="success">Session saved to your Progress Dashboard.</Alert>
          <button
            onClick={() =>
              downloadPdf(`/api/sessions/${result.session_id}/report.pdf`, 'interview_report.pdf').catch((e) =>
                setError(e.message),
              )
            }
          >
            📄 Download this session as a PDF report
          </button>
        </div>
      ) : null}
    </section>
  )
}
