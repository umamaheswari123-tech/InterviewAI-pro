import { useState } from 'react'
import { api } from '../api'
import { Alert, Bar, Expander, Metric } from '../components/ui'
import { Timer, useCountdown, fmt } from '../components/Countdown'
import HintBox from '../components/Hints'

// Practice presets only set how many questions, how long and the negative marking.
// They are NOT the official patterns of these companies: always check the current notification.
export const PRESETS = {
  quick: { label: 'Quick practice', n: 10, minutes: 12, negative: 0 },
  tcs: { label: 'TCS-style (practice)', n: 20, minutes: 30, negative: 0 },
  infosys: { label: 'Infosys-style (practice)', n: 15, minutes: 25, negative: 0 },
  wipro: { label: 'Wipro-style (practice)', n: 20, minutes: 25, negative: 0.25 },
  cognizant: { label: 'Cognizant-style (practice)', n: 20, minutes: 30, negative: 0 },
}

export function markScore(details, negative) {
  const correct = details.filter((d) => d.correct).length
  const wrong = details.filter((d) => d.your_answer !== null && d.your_answer !== undefined && !d.correct).length
  const skipped = details.length - correct - wrong
  const marks = Math.round((correct - wrong * negative) * 100) / 100
  return {
    correct,
    wrong,
    skipped,
    marks,
    percent: details.length ? Math.round(((100 * Math.max(marks, 0)) / details.length) * 10) / 10 : 0,
  }
}

function Running({ qs, cfg, onFinish }) {
  const [i, setI] = useState(0)
  const [picked, setPicked] = useState({})
  const [marked, setMarked] = useState({})
  const [done, setDone] = useState(false)
  const total = cfg.minutes * 60
  const finish = (auto = false) => {
    if (!done) {
      setDone(true)
      onFinish(picked, total - left, auto)
    }
  }
  const left = useCountdown(total, () => finish(true), 0, !done)
  const q = qs[i]
  const answered = qs.filter((x) => picked[x.id] !== undefined).length
  return (
    <div>
      <div className="row between">
        <strong>
          Question {i + 1} of {qs.length}
        </strong>
        <Timer left={left} total={total} />
      </div>
      <div className="palette" aria-label="Question palette">
        {qs.map((x, k) => (
          <button
            key={x.id}
            type="button"
            aria-label={`Go to question ${k + 1}${picked[x.id] !== undefined ? ', answered' : ''}${marked[x.id] ? ', marked' : ''}`}
            className={`pal ${k === i ? 'cur' : ''} ${picked[x.id] !== undefined ? 'ans' : ''} ${marked[x.id] ? 'mark' : ''}`}
            onClick={() => setI(k)}
          >
            {k + 1}
          </button>
        ))}
      </div>
      <p className="muted small">
        Answered {answered}/{qs.length}. ⚑ = marked for review.
        {cfg.negative ? ` Wrong answers lose ${cfg.negative} mark.` : ''}
      </p>
      <fieldset className="card">
        <legend>
          <strong>{q.question}</strong>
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
        <div className="row">
          <button
            type="button"
            onClick={() => {
              const p = { ...picked }
              delete p[q.id]
              setPicked(p)
            }}
          >
            Clear answer
          </button>
          <button type="button" onClick={() => setMarked({ ...marked, [q.id]: !marked[q.id] })}>
            {marked[q.id] ? '⚑ Unmark' : '⚐ Mark for review'}
          </button>
        </div>
      </fieldset>
      <div className="row">
        <button onClick={() => setI(Math.max(0, i - 1))} disabled={i === 0}>
          ← Previous
        </button>
        <button onClick={() => setI(Math.min(qs.length - 1, i + 1))} disabled={i === qs.length - 1}>
          Next →
        </button>
        <button
          className="primary"
          onClick={() => {
            if (
              answered === qs.length ||
              window.confirm(`${qs.length - answered} question(s) are not answered. Submit now?`)
            )
              finish(false)
          }}
        >
          Submit test
        </button>
      </div>
    </div>
  )
}

export default function TimedTest() {
  const [preset, setPreset] = useState('tcs')
  const [custom, setCustom] = useState({ n: 15, minutes: 20, negative: 0 })
  const [qs, setQs] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const cfg = preset === 'custom' ? { label: 'Custom', ...custom } : PRESETS[preset]

  async function start() {
    setError('')
    setBusy(true)
    setResult(null)
    try {
      setQs(await api.aptitudeQuestions('all', cfg.n))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  async function finish(picked, used, auto) {
    try {
      const a = {}
      qs.forEach((q) => {
        a[q.id] = picked[q.id] ?? null
      })
      const r = await api.submitAptitude({ category: 'all', answers: a })
      setResult({ ...r, used, auto, marks: markScore(r.details, cfg.negative) })
      setQs(null)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <section>
      <h2>⏱️ Timed Test</h2>
      <HintBox page="timed" />
      <Alert>{error}</Alert>
      {!qs && !result ? (
        <div className="card">
          <label>
            Format
            <select value={preset} onChange={(e) => setPreset(e.target.value)} aria-label="Test format">
              {Object.entries(PRESETS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v.label}: {v.n} questions, {v.minutes} min{v.negative ? `, −${v.negative} per wrong` : ''}
                </option>
              ))}
              <option value="custom">Custom</option>
            </select>
          </label>
          {preset === 'custom' ? (
            <div className="grid3">
              <label>
                Questions
                <input
                  type="number"
                  min="5"
                  max="30"
                  value={custom.n}
                  onChange={(e) => setCustom({ ...custom, n: Math.min(30, Math.max(5, +e.target.value || 5)) })}
                />
              </label>
              <label>
                Minutes
                <input
                  type="number"
                  min="3"
                  max="90"
                  value={custom.minutes}
                  onChange={(e) => setCustom({ ...custom, minutes: Math.min(90, Math.max(3, +e.target.value || 3)) })}
                />
              </label>
              <label>
                Negative marking
                <select value={custom.negative} onChange={(e) => setCustom({ ...custom, negative: +e.target.value })}>
                  <option value={0}>None</option>
                  <option value={0.25}>−0.25 per wrong</option>
                  <option value={0.33}>−0.33 per wrong</option>
                </select>
              </label>
            </div>
          ) : null}
          <p className="muted small">
            These formats only set the number of questions, the time and the negative marking for practice. They are{' '}
            <strong>not</strong> the companies' official patterns: check the current notification of the company you are
            applying to. The practice bank has 60 aptitude questions, so repeats are likely.
          </p>
          <button className="primary" onClick={start} disabled={busy}>
            ▶️ Start the timed test
          </button>
        </div>
      ) : null}
      {qs ? <Running qs={qs} cfg={cfg} onFinish={finish} /> : null}
      {result ? (
        <div className="card" data-testid="timed-result">
          <h3>
            Result: {result.marks.marks} / {result.total} marks ({result.marks.percent}%)
          </h3>
          {result.auto ? <Alert kind="warn">Time ended, so your answers were submitted automatically.</Alert> : null}
          <div className="metrics">
            <Metric label="Correct" value={result.marks.correct} />
            <Metric
              label="Wrong"
              value={result.marks.wrong}
              hint={cfg.negative ? `−${cfg.negative} each` : 'no penalty'}
            />
            <Metric label="Skipped" value={result.marks.skipped} />
            <Metric label="Time used" value={fmt(result.used)} />
          </div>
          <Bar label="Score" value={result.marks.percent} />
          <p className="muted small">
            Negative marking is applied only to the marks shown on this page. Your progress dashboard saves the plain
            score ({result.score}/{result.total}).
          </p>
          {Object.entries(result.by_category || {}).map(([c, v]) => (
            <p key={c} className="small">
              {c}: {v.score}/{v.total}
            </p>
          ))}
          <h4>Review</h4>
          {result.details.map((d, k) => (
            <Expander
              key={d.id}
              title={`${d.correct ? '✅' : d.your_answer === null ? '➖' : '❌'} Q${k + 1}. ${d.question}`}
            >
              <p>
                Your answer:{' '}
                {d.your_answer === null || d.your_answer === undefined ? 'not answered' : d.options[d.your_answer]}
              </p>
              <p>Correct answer: {d.options[d.correct_answer]}</p>
              <p className="muted small">{d.explanation}</p>
            </Expander>
          ))}
          <button onClick={() => setResult(null)}>🔄 Take another test</button>
        </div>
      ) : null}
    </section>
  )
}
