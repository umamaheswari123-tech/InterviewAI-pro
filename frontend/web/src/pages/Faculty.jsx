import { useEffect, useMemo, useState } from 'react'
import { api, downloadPdf } from '../api'
import { Alert, Bar, Metric } from '../components/ui'
import HintBox from '../components/Hints'

export default function Faculty() {
  const [data, setData] = useState(null)
  const [q, setQ] = useState('')
  const [sort, setSort] = useState('readiness')
  const [error, setError] = useState('')
  useEffect(() => {
    api
      .facultyBatch()
      .then(setData)
      .catch((e) => setError(e.message))
  }, [])

  const rows = useMemo(() => {
    if (!data) return []
    const r = data.students.filter((s) => s.username.toLowerCase().includes(q.trim().toLowerCase()))
    const key = {
      readiness: (s) => s.readiness ?? -1,
      interviews: (s) => s.interviews,
      resume: (s) => s.resume_score ?? -1,
      name: (s) => s.username,
    }[sort]
    return [...r].sort((a, b) => (sort === 'name' ? (key(a) < key(b) ? -1 : 1) : key(a) - key(b)))
  }, [data, q, sort])

  return (
    <section>
      <h2>👩‍🏫 Faculty view</h2>
      <HintBox page="faculty" />
      <Alert>{error}</Alert>
      {data ? (
        <div>
          <p className="muted small">
            Shows progress numbers only (scores and last activity). Students' answers, resume text and e-mail addresses
            are never shown here.
          </p>
          <div className="metrics">
            <Metric label="Students" value={data.summary.total} />
            <Metric label="Inactive 14+ days" value={data.summary.inactive} />
            <Metric
              label="Average readiness"
              value={data.summary.avg_readiness === null ? '—' : `${data.summary.avg_readiness}`}
            />
          </div>
          <div className="card">
            <h3>Readiness distribution</h3>
            {Object.entries(data.summary.distribution).map(([k, v]) => (
              <Bar
                key={k}
                label={`${k}: ${v} student(s)`}
                value={data.summary.total ? Math.round((100 * v) / data.summary.total) : 0}
              />
            ))}
            {data.summary.needs_attention.length ? (
              <p>
                <strong>Needs attention:</strong> {data.summary.needs_attention.join(', ')}
              </p>
            ) : (
              <p className="muted">Nobody needs attention right now.</p>
            )}
          </div>
          <div className="row">
            <label>
              Search
              <input
                type="search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                aria-label="Search students"
                placeholder="username…"
              />
            </label>
            <label>
              Sort by
              <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort students">
                <option value="readiness">Readiness (lowest first)</option>
                <option value="interviews">Interviews (fewest first)</option>
                <option value="resume">Resume score (lowest first)</option>
                <option value="name">Name</option>
              </select>
            </label>
            <button
              onClick={() =>
                downloadPdf('/api/faculty/batch.csv', 'batch_progress.csv').catch((e) => setError(e.message))
              }
            >
              ⬇️ Download CSV
            </button>
          </div>
          <table>
            <thead>
              <tr>
                <th>Student</th>
                <th>Readiness</th>
                <th>Interviews</th>
                <th>Avg interview</th>
                <th>Resume</th>
                <th>Aptitude tests</th>
                <th>Last active</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr key={s.username} className={s.inactive ? 'inactive' : ''}>
                  <td>{s.username}</td>
                  <td>
                    {s.readiness ?? '—'} <span className="muted small">{s.level}</span>
                  </td>
                  <td>{s.interviews}</td>
                  <td>{s.avg_interview ?? '—'}</td>
                  <td>{s.resume_score ?? '—'}</td>
                  <td>{s.aptitude_tests}</td>
                  <td>
                    {s.last_active ? s.last_active.slice(0, 10) : 'never'}
                    {s.inactive ? ' ⚠️' : ''}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rows.length ? <p className="muted">No students match.</p> : null}
        </div>
      ) : error ? null : (
        <p className="muted">Loading…</p>
      )}
    </section>
  )
}
