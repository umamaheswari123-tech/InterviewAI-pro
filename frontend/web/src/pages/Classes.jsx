import { useEffect, useState } from 'react'
import { api } from '../api'
import { Alert } from '../components/ui'

// Cells starting with = + - @ are prefixed so a spreadsheet never runs them as formulas.
const cell = (v) =>
  `"${String(v ?? '')
    .replace(/^[=+\-@\t\r]/, "'$&")
    .replace(/"/g, '""')}"`

export function progressCsv(p) {
  const rows = [['Student', ...p.assignments.map((t) => t.title)], ...p.students.map((s) => [s.username, ...s.scores])]
  return rows.map((r) => r.map(cell).join(',')).join('\r\n')
}

function saveCsv(p, name) {
  const url = URL.createObjectURL(new Blob(['\ufeff', progressCsv(p)], { type: 'text/csv' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `${name.replace(/[^\w-]+/g, '_')}.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function Classes({ staff }) {
  const [data, setData] = useState({ owned: [], joined: [] })
  const [roles, setRoles] = useState([])
  const [allow, setAllow] = useState(false)
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [task, setTask] = useState({ title: '', role: '', due: '' })
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState('')

  const load = () =>
    api
      .classes()
      .then(setData)
      .catch((e) => setError(e.message))
  useEffect(() => {
    load()
    api
      .consent()
      .then((r) => setAllow(r.allow))
      .catch((e) => setError(e.message))
    if (staff)
      api
        .roles()
        .then(setRoles)
        .catch((e) => setError(e.message))
  }, [])
  const run = async (fn) => {
    setError('')
    try {
      await fn()
      await load()
    } catch (e) {
      setError(e.message)
    }
  }
  const show = (id) => run(async () => setProgress({ id, ...(await api.classProgress(id)) }))

  return (
    <section>
      <h2>🏫 Classes</h2>
      <Alert>{error}</Alert>
      <label className="card">
        <input
          type="checkbox"
          checked={allow}
          onChange={(e) => {
            const v = e.target.checked
            run(async () => setAllow((await api.setConsent(v)).allow))
          }}
        />{' '}
        Let faculty review my typed answers (your name is not shown) to check how accurate the scoring is. Applies to
        new interviews.
      </label>
      <form
        className="card"
        onSubmit={(e) => {
          e.preventDefault()
          run(async () => {
            await api.joinClass(code)
            setCode('')
          })
        }}
      >
        <label>
          Class code
          <input value={code} onChange={(e) => setCode(e.target.value)} required minLength={4} maxLength={12} />
        </label>
        <button className="primary">Join class</button>
      </form>
      {data.joined.map((c) => (
        <div className="card" key={c.id}>
          <h4>{c.name}</h4>
          {!c.assignments.length ? (
            <p className="muted">No assignments yet.</p>
          ) : (
            <ul>
              {c.assignments.map((t) => (
                <li key={t.id}>
                  {t.title}: {t.role} mock interview, due {t.due}. {t.best == null ? 'Not done' : `Best ${t.best}%`}
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}

      {staff ? (
        <div>
          <h3>My classes (faculty)</h3>
          <form
            className="card"
            onSubmit={(e) => {
              e.preventDefault()
              run(async () => {
                await api.createClass(name)
                setName('')
              })
            }}
          >
            <label>
              New class name
              <input value={name} onChange={(e) => setName(e.target.value)} required minLength={2} maxLength={80} />
            </label>
            <button className="primary">Create class</button>
          </form>
          {data.owned.map((c) => (
            <div className="card" key={c.id}>
              <h4>{c.name}</h4>
              <p>
                Join code: <b>{c.code}</b>
              </p>
              <button onClick={() => show(c.id)}>Open</button>{' '}
              <button
                className="danger"
                onClick={() =>
                  window.confirm(`Delete ${c.name}?`) &&
                  run(async () => {
                    await api.deleteClass(c.id)
                    setProgress(null)
                  })
                }
              >
                Delete
              </button>
              {progress && progress.id === c.id ? (
                <div>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault()
                      run(async () => {
                        await api.addAssignment(c.id, task)
                        setTask({ title: '', role: '', due: '' })
                        setProgress({ id: c.id, ...(await api.classProgress(c.id)) })
                      })
                    }}
                  >
                    <label>
                      Assignment title
                      <input
                        value={task.title}
                        onChange={(e) => setTask({ ...task, title: e.target.value })}
                        required
                        minLength={2}
                      />
                    </label>
                    <label>
                      Interview role
                      <select value={task.role} onChange={(e) => setTask({ ...task, role: e.target.value })} required>
                        <option value="">Choose…</option>
                        {roles.map((r) => (
                          <option key={r}>{r}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Due date
                      <input
                        type="date"
                        value={task.due}
                        onChange={(e) => setTask({ ...task, due: e.target.value })}
                        required
                      />
                    </label>
                    <button className="primary">Assign</button>
                  </form>
                  <button onClick={() => saveCsv(progress, c.name)}>Download CSV</button>
                  <div style={{ overflowX: 'auto' }}>
                    <table>
                      <thead>
                        <tr>
                          <th>Student</th>
                          {progress.assignments.map((t) => (
                            <th key={t.id}>{t.title}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {progress.students.map((s) => (
                          <tr key={s.id}>
                            <td>{s.username}</td>
                            {s.scores.map((v, i) => (
                              <td key={i}>{v == null ? '—' : `${v}%`}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : null}
            </div>
          ))}
          <Propose roles={roles} onError={setError} />
          <Review onError={setError} />
        </div>
      ) : null}
    </section>
  )
}

const NEW_Q = { role: '', type: 'technical', difficulty: 'medium', question: '', model_answer: '', keywords: '' }

function Propose({ roles, onError }) {
  const [q, setQ] = useState(NEW_Q)
  const [sent, setSent] = useState(false)
  const set = (k) => (e) => {
    setSent(false)
    setQ({ ...q, [k]: e.target.value })
  }
  return (
    <form
      className="card"
      onSubmit={async (e) => {
        e.preventDefault()
        onError('')
        try {
          await api.proposeQuestion(q)
          setQ(NEW_Q)
          setSent(true)
        } catch (err) {
          onError(err.message)
        }
      }}
    >
      <h3>Suggest a question</h3>
      <label>
        Question role
        <select value={q.role} onChange={set('role')} required>
          <option value="">Choose…</option>
          {roles.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
      </label>
      <label>
        Type
        <select value={q.type} onChange={set('type')}>
          <option>technical</option>
          <option>behavioral</option>
        </select>
      </label>
      <label>
        Difficulty
        <select value={q.difficulty} onChange={set('difficulty')}>
          <option>easy</option>
          <option>medium</option>
          <option>hard</option>
        </select>
      </label>
      <label>
        Question
        <textarea value={q.question} onChange={set('question')} required minLength={5} />
      </label>
      <label>
        Model answer
        <textarea value={q.model_answer} onChange={set('model_answer')} required minLength={5} />
      </label>
      <label>
        Keywords (comma-separated)
        <input value={q.keywords} onChange={set('keywords')} required minLength={2} />
      </label>
      <button className="primary">Send to admin</button>
      {sent ? <p className="muted">Sent. It goes live after an admin activates it.</p> : null}
    </form>
  )
}

function Review({ onError }) {
  const [item, setItem] = useState(null)
  const [report, setReport] = useState(null)
  const [busy, setBusy] = useState(false)
  const load = () =>
    Promise.all([api.reviewNext(), api.reviewReport()])
      .then(([n, r]) => {
        setItem(n.item)
        setReport(r)
      })
      .catch((e) => onError(e.message))
  useEffect(() => {
    load()
  }, [])
  async function rate(score) {
    setBusy(true)
    try {
      await api.reviewRate({ session_id: item.session_id, idx: item.idx, score })
    } catch (e) {
      onError(e.message)
    }
    await load()
    setBusy(false)
  }
  if (!report) return null
  return (
    <div className="card">
      <h3>Scorer check</h3>
      <p>
        Answers rated by two people: {report.rated_by_two} of {report.needed} needed.
      </p>
      {report.scorer_vs_humans != null ? (
        <p>
          Scorer vs humans: <b>{report.scorer_vs_humans}</b>. Rater agreement: {report.raters_agreement ?? 'n/a'} (rank
          correlation, 1 is perfect).
        </p>
      ) : null}
      {item ? (
        <div>
          <p>
            <b>{item.question}</b>
          </p>
          <p>{item.answer}</p>
          <p className="muted small">1 = very poor, 5 = excellent</p>
          <div className="row">
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} disabled={busy} onClick={() => rate(n)}>
                {n}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <p className="muted">No answers waiting for your rating.</p>
      )}
    </div>
  )
}
