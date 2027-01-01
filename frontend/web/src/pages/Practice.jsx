import { runInBrowser } from '../pyRunner'
import { useEffect, useState } from 'react'
import { api } from '../api'
import { Alert, Expander, Metric } from '../components/ui'

const LABELS = { quantitative: 'Quantitative Aptitude', logical: 'Logical Reasoning', verbal: 'Verbal Ability' }

export function Aptitude() {
  const [category, setCategory] = useState('all')
  const [n, setN] = useState(10)
  const [qs, setQs] = useState([])
  const [picked, setPicked] = useState({})
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  async function start() {
    setError('')
    setResult(null)
    setPicked({})
    try {
      setQs(await api.aptitudeQuestions(category, n))
    } catch (e) {
      setError(e.message)
    }
  }
  async function submit() {
    try {
      const answers = {}
      qs.forEach((q) => {
        answers[q.id] = picked[q.id] ?? null
      })
      setResult(await api.submitAptitude({ category, answers }))
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <section>
      <h2>🧮 Aptitude Round</h2>
      <div className="card grid2">
        <label>
          Section
          <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Section">
            <option value="all">All sections</option>
            {Object.entries(LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          Questions: {n}
          <input
            type="range"
            min="5"
            max="15"
            value={n}
            onChange={(e) => setN(Number(e.target.value))}
            aria-label="Number of aptitude questions"
          />
        </label>
      </div>
      <button className="primary" onClick={start}>
        ▶️ Start Aptitude Test
      </button>
      <Alert>{error}</Alert>
      {qs.length && !result ? (
        <div>
          {qs.map((q, i) => (
            <fieldset className="card" key={q.id}>
              <legend>
                <strong>
                  Q{i + 1}. [{LABELS[q.category]}]
                </strong>{' '}
                {q.question}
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
          <button className="primary" onClick={submit}>
            ✅ Submit Test
          </button>
        </div>
      ) : null}
      {result ? (
        <div className="results">
          <h3>📋 Aptitude Results</h3>
          <div className="metrics">
            <Metric label="Score" value={`${result.score} / ${result.total}`} />
            <Metric label="Percentage" value={`${result.percent}%`} />
          </div>
          {Object.entries(result.by_category).map(([c, v]) => (
            <p key={c}>
              <strong>{LABELS[c]}:</strong> {v.score} / {v.total}
            </p>
          ))}
          {result.details.map((d, i) => (
            <Expander key={d.id} title={`${d.correct ? '✅' : '❌'} Q${i + 1}: ${d.question}`}>
              <p>
                <strong>Your answer:</strong> {d.your_answer === null ? 'Not answered' : d.options[d.your_answer]}
              </p>
              <p>
                <strong>Correct answer:</strong> {d.options[d.correct_answer]}
              </p>
              <p>
                <strong>Explanation:</strong> {d.explanation}
              </p>
            </Expander>
          ))}
          <Alert kind="success">Result saved to your Progress Dashboard.</Alert>
        </div>
      ) : null}
    </section>
  )
}

// Unfinished code is kept in this browser, one draft per problem, so a refresh does not lose it.
const draftKey = (id) => `iai_code_${id}`
const loadDraft = (p) => {
  try {
    return localStorage.getItem(draftKey(p.id)) || p.starter
  } catch {
    return p.starter
  }
}
const saveDraft = (id, text) => {
  try {
    localStorage.setItem(draftKey(id), text)
  } catch {
    /* storage blocked */
  }
}

// Tab inserts 4 spaces and Enter keeps the indentation (one level more after ":"). Shift+Tab still moves focus.
export function editorKey(e, change) {
  const el = e.target
  let text
  if (e.key === 'Tab' && !e.shiftKey) text = '    '
  else if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent?.isComposing) {
    const line = el.value.slice(0, el.selectionStart).split('\n').pop()
    text = '\n' + line.match(/^ */)[0] + (line.trimEnd().endsWith(':') ? '    ' : '')
  } else return
  e.preventDefault()
  el.setRangeText(text, el.selectionStart, el.selectionEnd, 'end')
  change(el.value)
}

export function Coding() {
  const [problems, setProblems] = useState([])
  const [pid, setPid] = useState('')
  const [code, setCode] = useState('')
  const [outcome, setOutcome] = useState(null)
  const [enabled, setEnabled] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')

  useEffect(() => {
    api
      .capabilities()
      .then((c) => setEnabled(c.code_execution))
      .catch(() => {})
    api
      .codingProblems()
      .then((p) => {
        setProblems(p)
        if (p[0]) {
          setPid(p[0].id)
          setCode(loadDraft(p[0]))
        }
      })
      .catch((e) => setError(e.message))
  }, [])

  const problem = problems.find((p) => p.id === pid)
  function choose(e) {
    const p = problems.find((x) => x.id === e.target.value)
    setPid(p.id)
    setCode(loadDraft(p))
    setOutcome(null)
    setNote('')
  }
  async function run(save) {
    setError('')
    setNote('')
    setOutcome(null)
    setBusy(true)
    try {
      if (problem.harness) {
        const result = await runInBrowser(problem, code)
        setOutcome(result)
        if (save && result.ok) {
          await api.saveCodeResult({ problem_id: pid, passed: result.passed })
          setNote('Score saved.')
        }
      } else {
        const result = await api.submitCode({ problem_id: pid, code, save })
        setOutcome(result)
        if (save && result.ok) setNote('Score saved.')
      }
    } catch (e) {
      setError(e.message)
    }
    setBusy(false)
  }

  return (
    <section>
      <h2>💻 Coding Round</h2>
      {!enabled ? (
        <p className="muted small">
          Your Python runs inside your browser. The first run downloads Python and can take a while.
        </p>
      ) : null}
      <label>
        Choose a problem
        <select value={pid} onChange={choose} aria-label="Choose a problem">
          {problems.map((p) => (
            <option key={p.id} value={p.id}>
              {p.id} · {p.title} ({p.difficulty})
            </option>
          ))}
        </select>
      </label>
      {problem ? (
        <p>
          <strong>{problem.title}</strong> — {problem.statement}
        </p>
      ) : null}
      <textarea
        className="code"
        rows={12}
        value={code}
        onChange={(e) => {
          setCode(e.target.value)
          saveDraft(pid, e.target.value)
        }}
        onKeyDown={(e) =>
          editorKey(e, (v) => {
            setCode(v)
            saveDraft(pid, v)
          })
        }
        aria-label="Your solution"
        spellCheck={false}
      />
      <div className="row">
        <button
          disabled={!problem}
          onClick={() => {
            if (window.confirm('Replace your code with the starter code?')) {
              setCode(problem.starter)
              saveDraft(pid, problem.starter)
              setOutcome(null)
            }
          }}
        >
          Reset code
        </button>
        <button disabled={busy || !problem} onClick={() => run(false)}>
          ▶️ Run tests
        </button>
        <button className="primary" disabled={busy || !problem} onClick={() => run(true)}>
          ✅ Submit &amp; save score
        </button>
      </div>
      {busy ? <p className="muted">Running tests…</p> : null}
      {note ? <Alert kind="success">{note}</Alert> : null}
      <Alert>{error}</Alert>
      {outcome && !outcome.ok ? <Alert>{outcome.error}</Alert> : null}
      {outcome && outcome.ok ? (
        <div className="results">
          <div className="metrics">
            <Metric label="Test cases passed" value={`${outcome.passed} / ${outcome.total}`} />
            <Metric label="Score" value={`${outcome.percent}%`} />
          </div>
          {outcome.passed === outcome.total ? <Alert kind="success">All test cases passed!</Alert> : null}
          <table>
            <thead>
              <tr>
                <th>Input</th>
                <th>Expected</th>
                <th>Your output</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {outcome.cases.map((c, i) => (
                <tr key={i}>
                  <td>{c.args.map((a) => JSON.stringify(a)).join(', ')}</td>
                  <td>{JSON.stringify(c.expected)}</td>
                  <td>{c.got}</td>
                  <td>{c.ok ? '✅ Pass' : '❌ Fail'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  )
}
