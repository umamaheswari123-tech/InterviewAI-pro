import { useEffect, useState } from 'react'
import { api } from '../api'
import { Alert, Expander, LineChart, Metric } from '../components/ui'

const EMPTY_Q = { role: '', type: 'technical', difficulty: 'medium', question: '', model_answer: '', keywords: '' }
const toPayload = (q) => ({
  ...q,
  keywords: q.keywords
    .split(',')
    .map((k) => k.trim())
    .filter(Boolean),
})

function QuestionForm({ initial, onSave, label }) {
  const [q, setQ] = useState(initial)
  const set = (k) => (e) => setQ({ ...q, [k]: e.target.value })
  return (
    <form
      className="card"
      onSubmit={(e) => {
        e.preventDefault()
        onSave(toPayload(q)).then((ok) => ok && !initial.id && setQ(EMPTY_Q))
      }}
    >
      <label>
        Role
        <input value={q.role} onChange={set('role')} aria-label="Role" required />
      </label>
      <div className="grid2">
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
      </div>
      <label>
        Question
        <textarea rows={2} value={q.question} onChange={set('question')} aria-label="Question" required />
      </label>
      <label>
        Model answer
        <textarea rows={3} value={q.model_answer} onChange={set('model_answer')} aria-label="Model answer" required />
      </label>
      <label>
        Keywords (comma-separated)
        <input value={q.keywords} onChange={set('keywords')} aria-label="Keywords" required />
      </label>
      <button className="primary">{label}</button>
    </form>
  )
}

// Accepts a paged reply, or a plain list from an older server.
const asPage = (r) => (Array.isArray(r) ? { items: r, page: 1, pages: 1 } : r)
const NO_PAGE = { items: [], page: 1, pages: 1 }

function Pager({ data, onPage }) {
  if (data.pages <= 1) return null
  return (
    <div className="row">
      <button disabled={data.page <= 1} onClick={() => onPage(data.page - 1)}>
        Previous
      </button>
      <span className="muted small">
        Page {data.page} of {data.pages}
      </span>
      <button disabled={data.page >= data.pages} onClick={() => onPage(data.page + 1)}>
        Next
      </button>
    </div>
  )
}

export default function Admin() {
  const [tab, setTab] = useState('stats')
  const [stats, setStats] = useState(null)
  const [userData, setUsers] = useState(NO_PAGE)
  const [qData, setQs] = useState(NO_PAGE)
  const [uPage, setUPage] = useState(1)
  const [qPage, setQPage] = useState(1)
  const [audit, setAudit] = useState(NO_PAGE)
  const users = userData.items
  const qs = qData.items
  const [cats, setCats] = useState([])
  const [cat, setCat] = useState({ name: '', jd_text: '' })
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [analytics, setAnalytics] = useState(null)

  const load = () =>
    Promise.all([api.admin.stats(), api.admin.users(uPage), api.admin.questions(qPage), api.categories()])
      .then(([s, u, q, c]) => {
        setStats(s)
        setUsers(asPage(u))
        setQs(asPage(q))
        setCats(c)
      })
      .catch((e) => setError(e.message))
  useEffect(() => {
    load()
  }, [uPage, qPage])
  const loadAudit = (page) =>
    api.admin
      .audit(page)
      .then((r) => setAudit(asPage(r)))
      .catch((e) => setError(e.message))
  useEffect(() => {
    if (tab === 'audit') loadAudit(1)
  }, [tab])
  useEffect(() => {
    if (tab === 'analytics')
      api.admin
        .analytics()
        .then(setAnalytics)
        .catch((e) => setError(e.message))
  }, [tab])
  async function resetPw(u) {
    if (!window.confirm(`Create a temporary password for ${u.username}?`)) return
    try {
      const r = await api.admin.resetPassword(u.id)
      setInfo(
        `Temporary password for ${r.username}: ${r.temporary_password} (shown once. Ask them to change it after logging in.)`,
      )
    } catch (e) {
      setError(e.message)
    }
  }
  async function importCsv(e) {
    const f = e.target.files[0]
    e.target.value = ''
    if (!f) return
    setError('')
    setInfo('')
    try {
      const r = await api.admin.importQuestions(f)
      setInfo(`Imported ${r.added} question(s).${r.errors.length ? ' Skipped: ' + r.errors.join(' | ') : ''}`)
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  const act =
    (fn) =>
    async (...a) => {
      setError('')
      try {
        await fn(...a)
        await load()
        return true
      } catch (e) {
        setError(e.message)
        return false
      }
    }

  return (
    <section>
      <h2>🛠️ Admin Panel</h2>
      <div className="tabs">
        {['stats', 'questions', 'users', 'categories', 'analytics', 'audit'].map((t) => (
          <button key={t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>
            {
              {
                stats: '📈 System stats',
                questions: '❓ Questions',
                users: '👥 Users',
                categories: '🗂️ Job categories',
                analytics: '📊 Analytics',
                audit: '🧾 Audit log',
              }[t]
            }
          </button>
        ))}
      </div>
      <Alert>{error}</Alert>
      {info ? <Alert kind="success">{info}</Alert> : null}

      {tab === 'stats' && stats ? (
        <div>
          <div className="metrics">
            <Metric label="Registered users" value={stats.users} />
            <Metric label="Interview sessions" value={stats.sessions} />
            <Metric label="Aptitude attempts" value={stats.aptitude_attempts} />
            <Metric label="Coding submissions" value={stats.coding_attempts} />
            <Metric label="Custom questions" value={stats.custom_questions} />
          </div>
          <div className="metrics">
            <Metric label="Avg interview score" value={`${stats.avg_interview_score}%`} />
            <Metric label="Avg aptitude score" value={`${stats.avg_aptitude_percent}%`} />
            <Metric
              label="Database"
              value={stats.database + (stats.db_size_kb != null ? ` (${stats.db_size_kb} KB)` : '')}
            />
          </div>
          {Object.keys(stats.sessions_per_day).length ? (
            <LineChart
              title="Interview sessions per day (count)"
              series={{ Sessions: Object.values(stats.sessions_per_day).map((v) => Math.min(100, v)) }}
            />
          ) : null}
        </div>
      ) : null}

      {tab === 'questions' ? (
        <div>
          <div className="card">
            <h4>📥 Import questions from CSV</h4>
            <p className="muted small">
              Columns: role, type (technical/behavioral), difficulty (easy/medium/hard), question, model_answer,
              keywords (separated by ;). Bad rows are skipped and listed; up to 500 rows.
            </p>
            <input type="file" accept=".csv,text/csv" onChange={importCsv} aria-label="CSV file" />
          </div>
          <h4>Add a custom interview question</h4>
          <QuestionForm initial={EMPTY_Q} label="Add question" onSave={act(api.admin.addQuestion)} />
          <h4>Existing custom questions</h4>
          {!qs.length ? (
            <p className="muted">No custom questions yet. The built-in question bank is always available.</p>
          ) : null}
          {qs.map((q) => (
            <Expander
              key={q.id}
              title={`#${q.id} · ${q.role} · ${q.type} · ${q.difficulty}${q.active ? '' : ' (inactive)'} — ${q.question.slice(0, 60)}`}
            >
              <QuestionForm
                initial={{ ...q, keywords: q.keywords.join(', ') }}
                label="Save changes"
                onSave={(p) => act(api.admin.updateQuestion)(q.id, p)}
              />
              <div className="row">
                <button onClick={() => act(api.admin.setActive)(q.id, !q.active)}>
                  {q.active ? 'Deactivate' : 'Activate'}
                </button>
                <button className="danger" onClick={() => act(api.admin.deleteQuestion)(q.id)}>
                  Delete
                </button>
              </div>
            </Expander>
          ))}
          <Pager data={qData} onPage={setQPage} />
        </div>
      ) : null}

      {tab === 'analytics' ? (
        <div>
          {analytics ? (
            <div>
              <h4>Practice per role</h4>
              {analytics.roles.length ? (
                <table>
                  <thead>
                    <tr>
                      <th>Role</th>
                      <th>Attempts</th>
                      <th>Average</th>
                      <th>Best</th>
                      <th>Lowest</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.roles.map((r) => (
                      <tr key={r.role}>
                        <td>{r.role}</td>
                        <td>{r.attempts}</td>
                        <td>{r.avg_score}%</td>
                        <td>{r.best}%</td>
                        <td>{r.worst}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="muted">No interviews yet.</p>
              )}
              <h4>Hardest questions (2+ attempts)</h4>
              {analytics.hardest_questions.length ? (
                <table>
                  <thead>
                    <tr>
                      <th>Role</th>
                      <th>Question</th>
                      <th>Attempts</th>
                      <th>Average</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.hardest_questions.map((q, i) => (
                      <tr key={i}>
                        <td>{q.role}</td>
                        <td>{q.question}</td>
                        <td>{q.attempts}</td>
                        <td>{q.avg_score}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="muted">Not enough data yet.</p>
              )}
            </div>
          ) : (
            <p className="muted">Loading…</p>
          )}
        </div>
      ) : null}

      {tab === 'users' ? (
        <div>
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Username</th>
                <th>Email</th>
                <th>Role</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>{u.id}</td>
                  <td>{u.username}</td>
                  <td>{u.email}</td>
                  <td>{u.role}</td>
                  <td>{u.created_at}</td>
                  <td>
                    <button onClick={() => act(api.admin.setRole)(u.id, u.role === 'admin' ? 'user' : 'admin')}>
                      {u.role === 'admin' ? 'Demote' : 'Make admin'}
                    </button>{' '}
                    {u.role !== 'admin' ? (
                      <button onClick={() => act(api.admin.setRole)(u.id, u.role === 'faculty' ? 'user' : 'faculty')}>
                        {u.role === 'faculty' ? 'Make student' : 'Make faculty'}
                      </button>
                    ) : null}{' '}
                    <button onClick={() => resetPw(u)}>Reset password</button>{' '}
                    <button
                      className="danger"
                      onClick={() =>
                        window.confirm(`Delete ${u.username} and all their data?`) && act(api.admin.deleteUser)(u.id)
                      }
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager data={userData} onPage={setUPage} />
          <p className="muted small">Passwords are hashed and never visible, even to admins.</p>
        </div>
      ) : null}

      {tab === 'audit' ? (
        <div>
          {!audit.items.length ? (
            <p className="muted">No actions recorded yet.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Who</th>
                  <th>Action</th>
                  <th>Target</th>
                </tr>
              </thead>
              <tbody>
                {audit.items.map((a) => (
                  <tr key={a.id}>
                    <td>{a.timestamp}</td>
                    <td>{a.actor}</td>
                    <td>{a.action}</td>
                    <td>{a.target}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <Pager data={audit} onPage={loadAudit} />
        </div>
      ) : null}

      {tab === 'categories' ? (
        <div>
          <p className="muted">Categories appear as templates in the Resume Analyzer.</p>
          <form
            className="card"
            onSubmit={(e) => {
              e.preventDefault()
              act(api.admin.addCategory)(cat).then((ok) => ok && setCat({ name: '', jd_text: '' }))
            }}
          >
            <label>
              Category name
              <input
                value={cat.name}
                onChange={(e) => setCat({ ...cat, name: e.target.value })}
                aria-label="Category name"
                required
              />
            </label>
            <label>
              Default job description
              <textarea
                rows={3}
                value={cat.jd_text}
                onChange={(e) => setCat({ ...cat, jd_text: e.target.value })}
                aria-label="Default job description"
                required
              />
            </label>
            <button className="primary">Add category</button>
          </form>
          {cats.map((c) => (
            <Expander key={c.id} title={c.name}>
              <p>{c.jd_text}</p>
              <button className="danger" onClick={() => act(api.admin.deleteCategory)(c.id)}>
                Delete category
              </button>
            </Expander>
          ))}
        </div>
      ) : null}
    </section>
  )
}
