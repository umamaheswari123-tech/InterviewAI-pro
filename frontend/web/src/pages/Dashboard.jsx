import { useEffect, useState } from 'react'
import { api, downloadPdf } from '../api'
import { Alert, Bar, Expander, LineChart, Metric, Resources, PasswordInput } from '../components/ui'
import { PreferencesCard } from '../components/Prefs'
import HintBox from '../components/Hints'

const LABELS = {
  quantitative: 'Quantitative',
  logical: 'Logical',
  verbal: 'Verbal',
  coding: 'Coding Assessment',
  all: 'All sections',
}

export default function Dashboard({ user, onLogout, accountOnly = false }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [pw, setPw] = useState({ old_password: '', new_password: '' })
  const [ready, setReady] = useState(null)
  const [rc, setRc] = useState({ password: '', code: '' })

  const load = () =>
    api
      .dashboard()
      .then(setData)
      .catch((e) => setError(e.message))
  useEffect(() => {
    load()
    api
      .readiness()
      .then(setReady)
      .catch(() => {})
  }, [])
  async function newCode(e) {
    e.preventDefault()
    setError('')
    try {
      const r = await api.newRecoveryCode(rc.password)
      setRc({ password: '', code: r.recovery_code })
    } catch (err) {
      setError(err.message)
    }
  }

  async function changePw(e) {
    e.preventDefault()
    setError('')
    setMsg('')
    try {
      await api.changePassword(pw)
      setMsg('Password changed.')
      setPw({ old_password: '', new_password: '' })
    } catch (err) {
      setError(err.message)
    }
  }
  async function wipe() {
    if (!window.confirm('Permanently delete all your interview and aptitude history?')) return
    try {
      await api.deleteHistory()
      setMsg('History deleted.')
      load()
    } catch (err) {
      setError(err.message)
    }
  }
  async function deleteAccount() {
    if (!window.confirm('Permanently delete your account and all data?')) return
    try {
      await api.deleteAccount()
      onLogout()
    } catch (err) {
      setError(err.message)
    }
  }

  const account = (
    <>
      <p className="muted">
        Signed in as <strong>{user.username}</strong>. Your history is visible only to your account.
      </p>
      <EmailForm />
      <form onSubmit={changePw} className="card">
        <h4>🔑 Change my password</h4>
        <label>
          Current password
          <PasswordInput
            value={pw.old_password}
            onChange={(e) => setPw({ ...pw, old_password: e.target.value })}
            required
          />
        </label>
        <label>
          New password
          <PasswordInput
            value={pw.new_password}
            onChange={(e) => setPw({ ...pw, new_password: e.target.value })}
            required
          />
        </label>
        <button>Change password</button>
      </form>
      <form onSubmit={newCode} className="card">
        <h4>🔑 Recovery code</h4>
        <p className="muted small">
          Lets you reset a forgotten password without e-mail. Making a new code cancels the old one.
        </p>
        <label>
          Your password
          <PasswordInput value={rc.password} onChange={(e) => setRc({ ...rc, password: e.target.value })} required />
        </label>
        <button>Show a new recovery code</button>
        {rc.code ? (
          <p className="code" data-testid="new-recovery-code">
            {rc.code}
          </p>
        ) : null}
      </form>
      <div className="row">
        <button onClick={wipe}>🗑️ Delete my history</button>
        <button className="danger" onClick={deleteAccount}>
          ⚠️ Delete my account
        </button>
      </div>
    </>
  )
  if (accountOnly)
    return (
      <section>
        <h2>⚙️ My Account</h2>
        <Alert>{error}</Alert>
        {msg ? <Alert kind="success">{msg}</Alert> : null}
        {account}
      </section>
    )

  if (!data)
    return (
      <section>
        <h2>📊 Progress Dashboard</h2>
        <Alert>{error}</Alert>
        <p className="muted">Loading…</p>
      </section>
    )
  const s = data.sessions
  const dims = data.dimension_averages
  const best = Object.keys(dims).sort((a, b) => dims[b] - dims[a])[0]
  const worst = Object.keys(dims).sort((a, b) => dims[a] - dims[b])[0]

  return (
    <section>
      <h2>📊 Progress Dashboard</h2>
      <HintBox page="dashboard" />
      {ready ? (
        <div className="card" data-testid="readiness">
          <h3>
            🎯 Placement readiness: {ready.score}/100 <span className="muted">({ready.level})</span>
          </h3>
          <Bar label="Readiness" value={ready.score} />
          <div className="metrics">
            {ready.components.map((c) => (
              <Metric
                key={c.name}
                label={c.name}
                value={c.value === null ? 'not tried' : `${Math.round(c.value)}%`}
                hint={`weight ${c.weight}`}
              />
            ))}
          </div>
          {ready.next_actions.length ? (
            <div>
              <strong>Do next:</strong>
              <ul>
                {ready.next_actions.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <p className="muted small">
            Built only from what you have done. Parts you have not tried are left out, not counted as zero.
          </p>
        </div>
      ) : null}
      {data.learning_path ? (
        <div className="card" data-testid="learning-path">
          <h4>🧭 Your learning path</h4>
          {data.learning_path.has_data ? (
            <div>
              <div className="metrics">
                <Metric label="Level" value={data.learning_path.level} hint={`ability ${data.learning_path.ability}`} />
                <Metric label="Trend" value={data.learning_path.trend} />
                <Metric label="Next difficulty" value={data.learning_path.recommended_difficulty} />
                <Metric label="Weakest area" value={data.learning_path.weakest_dimension} />
              </div>
              <ul>
                {data.learning_path.next_steps.map((s, k) => (
                  <li key={k}>{s}</li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="muted">{data.learning_path.message}</p>
          )}
        </div>
      ) : null}
      <PreferencesCard />
      <Alert>{error}</Alert>
      <Alert kind="success">{msg}</Alert>
      <h3>🎤 Interviews</h3>
      {!s.length ? (
        <p className="muted">
          No mock interview sessions yet. Complete one under “Mock Interview” to see your progress here.
        </p>
      ) : (
        <div>
          <LineChart
            title="Score trend across sessions"
            series={{
              Overall: s.map((x) => x.summary.avg_overall_score),
              Relevance: s.map((x) => x.summary.avg_relevance),
              Confidence: s.map((x) => x.summary.avg_confidence),
              Clarity: s.map((x) => x.summary.avg_clarity),
            }}
          />
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Date</th>
                <th>Role</th>
                <th>Overall</th>
                <th>Relevance</th>
                <th>Coverage</th>
                <th>Confidence</th>
                <th>Clarity</th>
                <th>Report</th>
              </tr>
            </thead>
            <tbody>
              {s.map((x, i) => (
                <tr key={x.id}>
                  <td>{i + 1}</td>
                  <td>{x.timestamp}</td>
                  <td>{x.role}</td>
                  <td>{x.summary.avg_overall_score}%</td>
                  <td>{x.summary.avg_relevance}%</td>
                  <td>{x.summary.avg_keyword_coverage}%</td>
                  <td>{x.summary.avg_confidence}%</td>
                  <td>{x.summary.avg_clarity}%</td>
                  <td>
                    <button
                      onClick={() =>
                        downloadPdf(`/api/sessions/${x.id}/report.pdf`, `interview_report_${x.id}.pdf`).catch((e) =>
                          setError(e.message),
                        )
                      }
                    >
                      PDF
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <button
            onClick={() =>
              downloadPdf('/api/report/progress.pdf', 'progress_report.pdf').catch((e) => setError(e.message))
            }
          >
            📄 Download full progress report (PDF with graphs)
          </button>
          <h4>Strengths &amp; weaknesses across ALL sessions</h4>
          <Alert kind="success">
            💪 Strongest area: {best} (avg {dims[best]}%)
          </Alert>
          <Alert kind="error">
            🎯 Needs most work: {worst} (avg {dims[worst]}%)
          </Alert>
          {Object.entries(dims).map(([k, v]) => (
            <Bar key={k} label={k} value={v} />
          ))}
          {data.missed_concepts.length ? (
            <div>
              <h4>🔁 Concepts you keep missing</h4>
              <Resources items={data.missed_concepts} />
            </div>
          ) : null}
        </div>
      )}
      <h3>🧮 Aptitude &amp; Coding</h3>
      {!data.aptitude.length ? (
        <p className="muted">No aptitude or coding results yet.</p>
      ) : (
        <div>
          <LineChart title="Aptitude / coding score trend" series={{ Percent: data.aptitude.map((a) => a.percent) }} />
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Date</th>
                <th>Section</th>
                <th>Score</th>
                <th>Percent</th>
              </tr>
            </thead>
            <tbody>
              {data.aptitude.map((a, i) => (
                <tr key={a.id}>
                  <td>{i + 1}</td>
                  <td>{a.timestamp}</td>
                  <td>{LABELS[a.category] || a.category}</td>
                  <td>
                    {a.score}/{a.total}
                  </td>
                  <td>{a.percent}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Expander title="🔒 My account & data">{account}</Expander>
    </section>
  )
}

function EmailForm() {
  const [v, setV] = useState({ email: '', password: '' })
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const set = (k) => (e) => setV({ ...v, [k]: e.target.value })
  async function save(e) {
    e.preventDefault()
    setMsg('')
    setError('')
    try {
      await api.changeEmail(v)
      setMsg('Email saved.')
      setV({ email: '', password: '' })
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <form className="card" onSubmit={save}>
      <h3>Add or change email</h3>
      <label>
        New email
        <input type="email" value={v.email} onChange={set('email')} required />
      </label>
      <label>
        Password to confirm
        <PasswordInput value={v.password} onChange={set('password')} autoComplete="current-password" required />
      </label>
      {msg ? <p className="muted">{msg}</p> : null}
      <Alert>{error}</Alert>
      <button className="primary">Save email</button>
    </form>
  )
}
