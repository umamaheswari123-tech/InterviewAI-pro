import { useEffect, useState } from 'react'
import { api } from '../api'
import { Alert, Bar, Metric } from '../components/ui'
import HintBox from '../components/Hints'
import { Timer, useCountdown } from '../components/Countdown'

const ROUND_SECONDS = { aptitude: 10 * 60, technical: 12 * 60, hr: 6 * 60 }

// shows the countdown of the running round and submits it automatically when time ends
function RoundTimer({ stage, onEnd }) {
  const total = ROUND_SECONDS[stage]
  const left = useCountdown(total, onEnd, stage, true)
  return <Timer left={left} total={total} />
}

const APT_N = 8
const TECH_N = 4
const HR_N = 2

function Interviewish({ title, qs, answers, setAnswers, onDone, onSkip, busy }) {
  return (
    <div>
      <h3>{title}</h3>
      {qs.map((q, i) => (
        <div className="card" key={q.id}>
          <p>
            <strong>
              Q{i + 1}. {q.question}
            </strong>
          </p>
          <textarea
            rows={4}
            aria-label={`${title} answer ${i + 1}`}
            placeholder="Type your answer…"
            value={answers[q.id] || ''}
            onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
          />
        </div>
      ))}
      <div className="row">
        <button className="primary" onClick={onDone} disabled={busy}>
          {busy ? 'Evaluating…' : 'Submit this round'}
        </button>
        <button onClick={onSkip}>Skip this round</button>
      </div>
    </div>
  )
}

export default function Simulation({ resumeCtx }) {
  const [roles, setRoles] = useState([])
  const [role, setRole] = useState('')
  const [stage, setStage] = useState('intro') // intro | aptitude | technical | hr | done
  const [scores, setScores] = useState({})
  const [qs, setQs] = useState([])
  const [picked, setPicked] = useState({})
  const [answers, setAnswers] = useState({})
  const [final, setFinal] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api
      .roles()
      .then((r) => {
        setRoles(r)
        setRole((x) => x || r[0] || '')
      })
      .catch(() => {})
  }, [])

  async function begin(next) {
    setError('')
    setBusy(true)
    setPicked({})
    setAnswers({})
    try {
      if (next === 'aptitude') setQs(await api.aptitudeQuestions('all', APT_N))
      else if (next === 'technical')
        setQs(
          (
            await api.startInterview({
              role,
              category: 'technical',
              difficulty: 'all',
              num_questions: TECH_N,
              use_resume: false,
            })
          ).questions,
        )
      else if (next === 'hr')
        setQs(
          (
            await api.startInterview({
              role,
              category: 'behavioral',
              difficulty: 'all',
              num_questions: HR_N,
              use_resume: false,
            })
          ).questions,
        )
      setStage(next)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  const order = ['aptitude', 'technical', 'hr']
  async function advance(from, patch) {
    const merged = { ...scores, ...patch }
    setScores(merged)
    const i = order.indexOf(from)
    if (i < order.length - 1) return begin(order[i + 1])
    setBusy(true)
    try {
      setFinal(
        await api.simulationSave({
          aptitude_pct: merged.aptitude ?? null,
          technical_score: merged.technical ?? null,
          hr_score: merged.hr ?? null,
        }),
      )
      setStage('done')
    } catch (e) {
      setError(
        e.message.includes('at least one')
          ? 'You skipped every round. Complete at least one to get a score.'
          : e.message,
      )
      setStage('intro')
      setScores({})
    } finally {
      setBusy(false)
    }
  }
  async function submitApt() {
    try {
      const a = {}
      qs.forEach((q) => {
        a[q.id] = picked[q.id] ?? null
      })
      const r = await api.submitAptitude({ category: 'all', answers: a })
      await advance('aptitude', { aptitude: r.percent })
    } catch (e) {
      setError(e.message)
    }
  }
  async function submitInterview(key) {
    setBusy(true)
    setError('')
    try {
      const r = await api.submitInterview({
        role,
        answers: qs.map((q) => ({ id: q.id, answer: answers[q.id] || '' })),
        missing_skills: [],
      })
      setBusy(false)
      await advance(key, { [key]: r.summary.avg_overall_score })
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }
  function reset() {
    setStage('intro')
    setScores({})
    setFinal(null)
    setError('')
  }

  return (
    <section>
      <h2>🏁 Placement Simulation</h2>
      <HintBox page="simulation" />
      <Alert>{error}</Alert>
      {stage === 'intro' ? (
        <div className="card">
          <p>
            Three rounds, one after another: <strong>Aptitude</strong> ({APT_N} questions), <strong>Technical</strong> (
            {TECH_N}) and <strong>HR</strong> ({HR_N}). Your score is weighted 25% / 45% / 30%. A skipped round is left
            out, not counted as zero. Each round has a timer (10, 12 and 6 minutes) and is submitted automatically when
            time ends.
          </p>
          <label>
            Target role
            <select value={role} onChange={(e) => setRole(e.target.value)} aria-label="Simulation role">
              {roles.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          <button className="primary" onClick={() => begin('aptitude')} disabled={!role || busy}>
            🏁 Start the simulation
          </button>
          {resumeCtx && resumeCtx.analyzed ? (
            <p className="muted small">
              Tip: your latest resume score is included in the readiness score shown at the end.
            </p>
          ) : null}
        </div>
      ) : null}
      {stage === 'aptitude' ? (
        <div>
          <h3>Round 1 of 3: Aptitude</h3>
          <RoundTimer stage="aptitude" onEnd={submitApt} />
          {qs.map((q, i) => (
            <fieldset className="card" key={q.id}>
              <legend>
                <strong>Q{i + 1}.</strong> {q.question}
              </legend>
              {q.options.map((o, k) => (
                <label className="inline" key={k}>
                  <input
                    type="radio"
                    name={q.id}
                    checked={picked[q.id] === k}
                    onChange={() => setPicked({ ...picked, [q.id]: k })}
                  />{' '}
                  {o}
                </label>
              ))}
            </fieldset>
          ))}
          <div className="row">
            <button className="primary" onClick={submitApt} disabled={busy}>
              Submit this round
            </button>
            <button onClick={() => advance('aptitude', {})}>Skip this round</button>
          </div>
        </div>
      ) : null}
      {stage === 'technical' ? <RoundTimer stage="technical" onEnd={() => submitInterview('technical')} /> : null}
      {stage === 'hr' ? <RoundTimer stage="hr" onEnd={() => submitInterview('hr')} /> : null}
      {stage === 'technical' ? (
        <Interviewish
          title="Round 2 of 3: Technical interview"
          qs={qs}
          answers={answers}
          setAnswers={setAnswers}
          busy={busy}
          onDone={() => submitInterview('technical')}
          onSkip={() => advance('technical', {})}
        />
      ) : null}
      {stage === 'hr' ? (
        <Interviewish
          title="Round 3 of 3: HR interview"
          qs={qs}
          answers={answers}
          setAnswers={setAnswers}
          busy={busy}
          onDone={() => submitInterview('hr')}
          onSkip={() => advance('hr', {})}
        />
      ) : null}
      {stage === 'done' && final ? (
        <div className="card" data-testid="simulation-result">
          <h3>🏁 Simulation score: {final.score}/100</h3>
          <div className="metrics">
            {final.rounds.map((r) => (
              <Metric key={r.name} label={r.name} value={`${r.value}%`} hint={`weight ${r.weight}`} />
            ))}
          </div>
          {final.skipped.length ? (
            <p className="muted small">Skipped: {final.skipped.join(', ')} (not counted).</p>
          ) : null}
          <h4>
            Placement readiness: {final.readiness.score}/100 ({final.readiness.level})
          </h4>
          <Bar label="Readiness" value={final.readiness.score} />
          {final.readiness.next_actions.length ? (
            <ul>
              {final.readiness.next_actions.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          ) : null}
          <button onClick={reset}>🔄 Run it again</button>
        </div>
      ) : null}
    </section>
  )
}
