import { useState } from 'react'
import { downloadPdf } from '../api'
import { Alert } from '../components/ui'

const FIELDS = [
  ['name', 'Full name', 1],
  ['contact', 'Email | phone | city | GitHub | LinkedIn', 1],
  ['role', 'Target role', 1],
  ['summary', 'Summary', 3],
  ['skills', 'Skills (comma-separated)', 2],
  ['experience', 'Experience / internship (one point per line)', 4],
  ['projects', 'Projects (one point per line)', 6],
  ['education', 'Education', 3],
  ['certifications', 'Certifications (one per line)', 3],
]
const EMPTY = Object.fromEntries(FIELDS.map(([k]) => [k, '']))

function saved(key) {
  try {
    return { ...EMPTY, ...JSON.parse(localStorage.getItem(key)) }
  } catch {
    return EMPTY
  }
}

export default function Builder({ user }) {
  const key = `iai_resume_${user.id}`
  const [r, setR] = useState(() => saved(key))
  const [error, setError] = useState('')
  const set = (k) => (e) => {
    const next = { ...r, [k]: e.target.value }
    setR(next)
    try {
      localStorage.setItem(key, JSON.stringify(next))
    } catch {
      /* storage full or blocked: keep in memory */
    }
  }
  async function get(kind) {
    setError('')
    if (r.name.trim().length < 2) return setError('Enter your name first.')
    try {
      await downloadPdf(`/api/resume/build/${kind}`, `resume.${kind}`, r)
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <section>
      <h2>📝 Resume Builder</h2>
      <p className="muted">
        Simple one-column layout. Only what you type goes in. If Target role matches a job category name, the skills it
        mentions are listed first. Your draft stays in this browser.
      </p>
      <Alert>{error}</Alert>
      <div className="card">
        {FIELDS.map(([k, label, rows]) => (
          <label key={k}>
            {label}
            {rows === 1 ? (
              <input value={r[k]} onChange={set(k)} />
            ) : (
              <textarea rows={rows} value={r[k]} onChange={set(k)} />
            )}
          </label>
        ))}
        <div className="row">
          <button className="primary" onClick={() => get('docx')}>
            Download Word
          </button>
          <button onClick={() => get('pdf')}>Download PDF</button>
          <button
            className="danger"
            onClick={() => {
              if (window.confirm('Clear the draft?')) {
                setR(EMPTY)
                try {
                  localStorage.removeItem(key)
                } catch {
                  /* ignore */
                }
              }
            }}
          >
            Clear
          </button>
        </div>
      </div>
    </section>
  )
}
