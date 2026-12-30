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
    setError(''); setResult(null); setPicked({})
    try { setQs(await api.aptitudeQuestions(category, n)) } catch (e) { setError(e.message) }
  }
  async function submit() {
    try {
      const answers = {}
      qs.forEach((q) => { answers[q.id] = picked[q.id] ?? null })
      setResult(await api.submitAptitude({ category, answers }))
    } catch (e) { setError(e.message) }
  }

  return (
    <section>
      <h2>🧮 Aptitude Round</h2>
      <div className="card grid2">
        <label>Section<select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Section">
          <option value="all">All sections</option>
          {Object.entries(LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Questions: {n}<input type="range" min="5" max="15" value={n} onChange={(e) => setN(Number(e.target.value))} aria-label="Number of aptitude questions" /></label>
      </div>
      <button className="primary" onClick={start}>▶️ Start Aptitude Test</button>
      <Alert>{error}</Alert>
      {qs.length && !result ? (
        <div>
          {qs.map((q, i) => (
            <fieldset className="card" key={q.id}>
              <legend><strong>Q{i + 1}. [{LABELS[q.category]}]</strong> {q.question}</legend>
              {q.options.map((o, k) => (
                <label className="inline" key={k}><input type="radio" name={q.id} checked={picked[q.id] === k}
                  onChange={() => setPicked({ ...picked, [q.id]: k })} /> {o}</label>
              ))}
            </fieldset>
          ))}
          <button className="primary" onClick={submit}>✅ Submit Test</button>
        </div>
      ) : null}
      {result ? (
        <div className="results">
          <h3>📋 Aptitude Results</h3>
          <div className="metrics"><Metric label="Score" value={`${result.score} / ${result.total}`} /><Metric label="Percentage" value={`${result.percent}%`} /></div>
          {Object.entries(result.by_category).map(([c, v]) => <p key={c}><strong>{LABELS[c]}:</strong> {v.score} / {v.total}</p>)}
          {result.details.map((d, i) => (
            <Expander key={d.id} title={`${d.correct ? '✅' : '❌'} Q${i + 1}: ${d.question}`}>
              <p><strong>Your answer:</strong> {d.your_answer === null ? 'Not answered' : d.options[d.your_answer]}</p>
              <p><strong>Correct answer:</strong> {d.options[d.correct_answer]}</p>
              <p><strong>Explanation:</strong> {d.explanation}</p>
            </Expander>
          ))}
          <Alert kind="success">Result saved to your Progress Dashboard.</Alert>
        </div>
      ) : null}
    </section>
  )
}

export function Coding() {
  const [problems, setProblems] = useState([])
  const [pid, setPid] = useState('')
  const [code, setCode] = useState('')
  const [outcome, setOutcome] = useState(null)
  const [enabled, setEnabled] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api.capabilities().then((c) => setEnabled(c.code_execution)).catch(() => {})
    api.codingProblems().then((p) => { setProblems(p); if (p[0]) { setPid(p[0].id); setCode(p[0].starter) } }).catch((e) => setError(e.message))
  }, [])

  const problem = problems.find((p) => p.id === pid)
  function choose(e) {
    const p = problems.find((x) => x.id === e.target.value)
    setPid(p.id); setCode(p.starter); setOutcome(null)
  }
  async function run(save) {
    setError('')
    try { setOutcome(await api.submitCode({ problem_id: pid, code, save })) } catch (e) { setError(e.message) }
  }

  if (!enabled) return <section><h2>💻 Coding Round</h2><Alert kind="warn">Code execution is disabled on this server (CODE_EXEC=off). Run the app locally to use the coding round.</Alert></section>
  return (
    <section>
      <h2>💻 Coding Round</h2>
      <label>Choose a problem<select value={pid} onChange={choose} aria-label="Choose a problem">
        {problems.map((p) => <option key={p.id} value={p.id}>{p.id} · {p.title} ({p.difficulty})</option>)}</select></label>
      {problem ? <p><strong>{problem.title}</strong> — {problem.statement}</p> : null}
      <textarea className="code" rows={12} value={code} onChange={(e) => setCode(e.target.value)} aria-label="Your solution" spellCheck={false} />
      <div className="row">
        <button onClick={() => run(false)}>▶️ Run tests</button>
        <button className="primary" onClick={() => run(true)}>✅ Submit &amp; save score</button>
      </div>
      <Alert>{error}</Alert>
      {outcome && !outcome.ok ? <Alert>{outcome.error}</Alert> : null}
      {outcome && outcome.ok ? (
        <div className="results">
          <div className="metrics"><Metric label="Test cases passed" value={`${outcome.passed} / ${outcome.total}`} /><Metric label="Score" value={`${outcome.percent}%`} /></div>
          {outcome.passed === outcome.total ? <Alert kind="success">All test cases passed!</Alert> : null}
          <table><thead><tr><th>Input</th><th>Expected</th><th>Your output</th><th>Result</th></tr></thead>
            <tbody>{outcome.cases.map((c, i) => (
              <tr key={i}><td>{c.args.map((a) => JSON.stringify(a)).join(', ')}</td><td>{JSON.stringify(c.expected)}</td><td>{c.got}</td><td>{c.ok ? '✅ Pass' : '❌ Fail'}</td></tr>))}</tbody></table>
        </div>
      ) : null}
    </section>
  )
}
