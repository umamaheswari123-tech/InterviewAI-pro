import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { Alert, Metric } from '../components/ui'
import { Dictate, SpeakButton, VoiceRecorder } from '../components/Media'
import { BodyLanguageReport, CameraSetup, IntegrityReport, ProctorPanel, useProctor } from '../components/Proctor'
import { trimFeedback, usePreferences } from '../components/Prefs'

// Select box with the company types and the named companies in two groups.
export function CompanySelect({ value, onChange, types }) {
  const kinds = (k) => (types || []).filter((t) => (t.kind || 'type') === k)
  return (
    <label>
      Target company (optional)
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Any company</option>
        <optgroup label="Company types">
          {kinds('type').map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </optgroup>
        <optgroup label="Companies">
          {kinds('company').map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </optgroup>
      </select>
    </label>
  )
}

export function CompanyInsights({ type, types }) {
  const p = (types || []).find((t) => t.id === type)
  if (!p) return null
  return (
    <div className="card" data-testid="company-insights">
      <h4>🏢 What {p.name} usually looks for</h4>
      <p>
        <strong>Typical rounds:</strong> {p.rounds.join(' → ')}
      </p>
      <ul>
        {p.looks_for.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
      <p>
        <strong>How to prepare:</strong>
      </p>
      <ul>
        {p.tips.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
      {p.sources ? (
        <p className="small">
          Sources:{' '}
          {p.sources.map((s, i) => (
            <span key={i}>
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.title}
              </a>
              {i < p.sources.length - 1 ? ' · ' : ''}
            </span>
          ))}
        </p>
      ) : null}
      <p className="muted small">{p.note}</p>
    </div>
  )
}

// One question at a time. After each answer the server re-estimates the candidate's level and picks the next
// question, so a strong candidate gets harder questions and a struggling one gets easier ones.
export default function Adaptive({ resumeCtx, presetRole = '' }) {
  const [roles, setRoles] = useState([])
  const [types, setTypes] = useState([])
  const [prefs] = usePreferences()
  const [caps, setCaps] = useState({ camera_check: false, voice_transcription: false })
  const [cfg, setCfg] = useState({ role: '', total: 5, company: '', pressure: false })
  const proctor = useProctor()
  const integrityRef = useRef(null)
  const shownAt = useRef(0)
  const firstKeyAt = useRef(null)
  const [step, setStep] = useState(null) // last server answer: next_question, theta, level, reason, trail
  const [answers, setAnswers] = useState([]) // [{id, answer, speech, delay_s, time_s, limit_s}]
  const [text, setText] = useState('')
  const [speech, setSpeech] = useState(null)
  const [left, setLeft] = useState(null)
  const [result, setResult] = useState(null)
  const [lastEval, setLastEval] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const limit = Number(prefs.pressure_seconds) || 120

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

  const body = (list) => ({
    role: cfg.role,
    total: Number(cfg.total),
    answers: list,
    level: resumeCtx.level || '',
    company_type: cfg.company,
    matched_skills: resumeCtx.matched,
    missing_skills: resumeCtx.missing,
  })

  function showQuestion() {
    shownAt.current = Date.now()
    firstKeyAt.current = null
    setText('')
    setSpeech(null)
    setLeft(cfg.pressure ? limit : null)
  }

  // pressure mode: countdown
  useEffect(() => {
    if (left === null || !step || !step.next_question) return undefined
    const id = setInterval(() => setLeft((s) => (s === null ? s : Math.max(0, s - 1))), 1000)
    return () => clearInterval(id)
  }, [step, left === null])

  async function start() {
    setError('')
    setResult(null)
    setLastEval(null)
    setAnswers([])
    setBusy(true)
    try {
      integrityRef.current = null
      if (proctor.cameraOn) proctor.begin()
      const s = await api.adaptiveStep(body([]))
      setStep(s)
      showQuestion()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function submitAnswer() {
    setError('')
    setBusy(true)
    const now = Date.now()
    const entry = {
      id: step.next_question.id,
      answer: text,
      speech: speech && !speech.silent ? speech : null,
      delay_s: Math.round(((firstKeyAt.current || now) - shownAt.current) / 100) / 10,
      time_s: Math.round((now - shownAt.current) / 100) / 10,
      limit_s: cfg.pressure ? limit : null,
    }
    const list = [...answers, entry]
    try {
      const s = await api.adaptiveStep(body(list))
      setAnswers(list)
      setStep(s)
      setLastEval(s.evaluations[s.evaluations.length - 1])
      if (s.finished) await finish(list)
      else showQuestion()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function finish(list) {
    if (!integrityRef.current) integrityRef.current = proctor.stop()
    const res = await api.submitInterview({
      role: cfg.role,
      missing_skills: resumeCtx.missing,
      answers: list,
      integrity: integrityRef.current,
    })
    setResult(res)
  }

  function onType(v) {
    if (firstKeyAt.current === null && v) firstKeyAt.current = Date.now()
    setText(v)
  }
  const onVoice = (res) => {
    if (res.text) onType(res.text)
    if (res.speech) setSpeech(res.speech)
  }
  const running = step && !step.finished && !result

  return (
    <section>
      <h2>🎯 Adaptive Mock Interview</h2>
      <p className="muted">
        One question at a time. After every answer your level is re-estimated and the next question gets harder or
        easier, as in the base paper's real-time adaptive learning. Learning pace: <strong>{prefs.pace}</strong> (change
        it on the dashboard).
      </p>
      {!running && !result ? (
        <div className="card grid4">
          <label>
            Job role
            <select value={cfg.role} onChange={(e) => setCfg({ ...cfg, role: e.target.value })}>
              {roles.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          <label>
            Questions
            <input
              type="number"
              min="2"
              max="10"
              value={cfg.total}
              onChange={(e) => setCfg({ ...cfg, total: e.target.value })}
            />
          </label>
          <CompanySelect value={cfg.company} onChange={(v) => setCfg({ ...cfg, company: v })} types={types} />
          <label className="inline">
            <input
              type="checkbox"
              checked={cfg.pressure}
              onChange={(e) => setCfg({ ...cfg, pressure: e.target.checked })}
            />{' '}
            ⏱️ Pressure mode: {limit}s per question
          </label>
        </div>
      ) : null}
      {!running && !result ? <CompanyInsights type={cfg.company} types={types} /> : null}
      {!running && !result ? <CameraSetup proctor={proctor} available={caps.camera_check} /> : null}
      {!running && !result ? (
        <div>
          <button className="primary" onClick={start} disabled={busy || !cfg.role}>
            {busy ? 'Preparing…' : '▶️ Start adaptive interview'}
          </button>
        </div>
      ) : null}
      <Alert>{error}</Alert>

      {running ? (
        <div>
          <ProctorPanel proctor={proctor} />
          <div className="card" data-testid="adaptive-status">
            <div className="metrics">
              <Metric label="Question" value={`${answers.length + 1} / ${cfg.total}`} />
              <Metric label="Your level" value={step.level} hint={`ability ${step.theta}`} />
              <Metric label="This question" value={step.next_question.difficulty} />
              {left !== null ? <Metric label="Time left" value={`${left}s`} /> : null}
            </div>
            <p className="muted small">🔁 {step.reason}</p>
            {lastEval ? (
              <Alert kind={lastEval.overall_score >= 70 ? 'success' : 'warn'}>
                Previous answer: {lastEval.overall_score}%. {lastEval.feedback[0] || ''}
              </Alert>
            ) : null}
          </div>
          <div className="card">
            <p>
              <strong>
                [{step.next_question.type} · {step.next_question.difficulty}] {step.next_question.question}
              </strong>
            </p>
            <SpeakButton text={step.next_question.question} />
            <VoiceRecorder available={caps.voice_transcription} onResult={onVoice} />
            <Dictate onText={(t) => setText((x) => (x + ' ' + t).trim())} />
            <textarea
              rows={6}
              aria-label="Your answer"
              placeholder="Type your answer…"
              value={text}
              onChange={(e) => onType(e.target.value)}
            />
            {left === 0 ? <Alert kind="warn">Time is up. In a real interview you would wrap up now.</Alert> : null}
            <button className="primary" onClick={submitAnswer} disabled={busy}>
              {busy
                ? 'Evaluating…'
                : answers.length + 1 === Number(cfg.total)
                  ? '✅ Submit last answer'
                  : '➡️ Submit and get next question'}
            </button>
          </div>
        </div>
      ) : null}

      {result ? (
        <div>
          <h3>Results</h3>
          <div className="metrics">
            <Metric label="Overall" value={`${result.summary.avg_overall_score}%`} />
            <Metric label="Final level" value={step.level} hint={`ability ${step.theta}`} />
          </div>
          <div className="card" data-testid="adaptive-trail">
            <h4>How the difficulty adapted</h4>
            <ul>
              {step.trail.map((t, i) => (
                <li key={i}>
                  Q{i + 1}: {t.difficulty} → scored {t.score}% → ability {t.theta_after}
                </li>
              ))}
            </ul>
          </div>
          {result.evaluations.map((ev, i) => (
            <div className="card" key={i}>
              <strong>
                Q{i + 1}. {ev.question}
              </strong>{' '}
              — {ev.overall_score}%
              {ev.timing ? (
                <p className="muted small">
                  ⏱️ Started after {ev.timing.delay_s}s, answered in {ev.timing.time_s}s
                </p>
              ) : null}
              {ev.insights ? (
                <p className="muted small">
                  🧠 Tone: {ev.insights.sentiment.label} · Coherence: {ev.insights.coherence.label}
                  {ev.insights.star ? ` · STAR: ${ev.insights.star.label}` : ''}
                  {ev.ml_quality
                    ? ` · ML quality estimate: ${ev.ml_quality.label} (${ev.ml_quality.probability}%)`
                    : ''}
                </p>
              ) : null}
              <ul>
                {trimFeedback(ev.feedback, prefs).map((f, j) => (
                  <li key={j}>{f}</li>
                ))}
              </ul>
            </div>
          ))}
          <IntegrityReport integrity={result.summary.integrity} />
          <BodyLanguageReport report={result.summary.body_language} />
          <button
            onClick={() => {
              setStep(null)
              setResult(null)
              setAnswers([])
            }}
          >
            🔄 New adaptive interview
          </button>
        </div>
      ) : null}
    </section>
  )
}
