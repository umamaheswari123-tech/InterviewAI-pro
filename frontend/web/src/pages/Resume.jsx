import { useEffect, useState } from 'react'
import { api, downloadPdf } from '../api'
import { Alert, Bar, Expander, LineChart, Metric, Resources, ScoreRing } from '../components/ui'
import HintBox from '../components/Hints'

// group roles by domain, 'Other' (admin-added roles) last
export function groupByDomain(cats) {
  const map = {}
  cats.forEach((c) => {
    ;(map[c.domain || 'Other'] = map[c.domain || 'Other'] || []).push(c)
  })
  return Object.entries(map).sort(([a], [b]) => (a === 'Other') - (b === 'Other') || a.localeCompare(b))
}

const STATUS_ICON = { pass: '✅', warn: '⚠️', fail: '❌' }

function ScoreSection({ rs }) {
  return (
    <div className="card" data-testid="resume-score">
      <div className="score-head">
        <ScoreRing value={rs.score} label="Resume score" />
        <div>
          <h3 style={{ margin: 0 }}>
            Your resume score: {rs.score}/100 <span className="muted">({rs.grade})</span>
          </h3>
          <p>{rs.summary}</p>
          <p className="muted small">
            Checked on contact details, sections, skills, content quality, length and education. This needs no job
            description.
          </p>
        </div>
      </div>
      {rs.categories.map((c) => (
        <Expander key={c.name} title={`${c.name}: ${c.score}/${c.max}`} open={c.score < c.max}>
          <Bar label="" value={Math.round((100 * c.score) / c.max)} />
          <ul className="checks">
            {c.checks.map((k) => (
              <li key={k.name}>
                {STATUS_ICON[k.status]} <strong>{k.name}</strong>{' '}
                <span className="muted small">
                  ({k.points}/{k.max})
                </span>
                <div className="muted small">Why it matters: {k.why}</div>
                {k.fix ? <div className="small">Fix: {k.fix}</div> : null}
              </li>
            ))}
          </ul>
        </Expander>
      ))}
      {rs.top_fixes.length ? (
        <div>
          <h4>🔧 Fix these first</h4>
          <ol>
            {rs.top_fixes.map((f, i) => (
              <li key={i}>{f}</li>
            ))}
          </ol>
        </div>
      ) : null}
    </div>
  )
}

function esc(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

// The text a parser really read from the file, with the job's skills highlighted (green = in your resume).
export function AtsPreview({ ats, jobSkills, matched }) {
  const words = [...new Set([...(jobSkills || []), ...(ats.skills || [])])]
    .filter(Boolean)
    .sort((a, b) => b.length - a.length)
  const pat = words.length ? new RegExp(`(?<![A-Za-z0-9+#])(${words.map(esc).join('|')})(?![A-Za-z0-9+#])`, 'gi') : null
  const parts = pat ? ats.excerpt.split(pat) : [ats.excerpt]
  const isMatched = (t) => matched.some((m) => m.toLowerCase() === t.toLowerCase())
  return (
    <div className="card" data-testid="ats-preview">
      <h4>🔍 How a parser reads your resume</h4>
      <p className="muted small">
        This is the text this app extracted from your file. If it looks mixed up or something is missing, a real
        employer system may read it the same way.
      </p>
      <p className="small">
        Sections found: {ats.sections.length ? ats.sections.join(', ') : 'none'} · Email{' '}
        {ats.contact.email ? '✅' : '❌'} · Phone {ats.contact.phone ? '✅' : '❌'} · LinkedIn{' '}
        {ats.contact.linkedin ? '✅' : '❌'} · GitHub {ats.contact.github ? '✅' : '❌'}
      </p>
      {ats.warnings.length ? (
        <ul>
          {ats.warnings.map((w) => (
            <li key={w} className="small">
              ⚠️ {w}
            </li>
          ))}
        </ul>
      ) : (
        <p className="small">✅ No layout problems detected.</p>
      )}
      <Expander title="Show the extracted text">
        <pre className="extracted">
          {parts.map((t, i) =>
            i % 2 === 1 ? (
              <mark key={i} className={isMatched(t) || !(jobSkills || []).length ? 'hit' : 'miss'}>
                {t}
              </mark>
            ) : (
              t
            ),
          )}
        </pre>
        <p className="muted small">
          Highlighted: skills of the target job
          {(jobSkills || []).length ? ' (green = also in your resume)' : ' found in your resume'}. Only the first part
          of the text is shown.
        </p>
      </Expander>
    </div>
  )
}

export default function Resume({ onAnalyzed, onStartInterview }) {
  const [file, setFile] = useState(null)
  const [jd, setJd] = useState('')
  const [cats, setCats] = useState([])
  const [search, setSearch] = useState('')
  const [domain, setDomain] = useState('')
  const [selected, setSelected] = useState('')
  const [out, setOut] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [history, setHistory] = useState([])
  const [aiOn, setAiOn] = useState(false)
  const [aiText, setAiText] = useState('')

  useEffect(() => {
    api
      .categories()
      .then(setCats)
      .catch(() => {})
    api
      .resumeHistory()
      .then(setHistory)
      .catch(() => {})
    api
      .capabilities()
      .then((c) => setAiOn(!!c.ai_coach))
      .catch(() => {})
  }, [])
  async function aiRewrite() {
    setError('')
    setAiText('')
    try {
      setAiText((await api.aiCoach({ kind: 'bullets', bullets: out.bullet_tips.map((b) => b.line) })).text)
    } catch (e) {
      setError(e.message)
    }
  }

  const domains = groupByDomain(cats).map(([d]) => d)
  const q = search.trim().toLowerCase()
  const shown = cats.filter(
    (c) =>
      (!domain || (c.domain || 'Other') === domain) && (!q || `${c.name} ${c.domain || ''}`.toLowerCase().includes(q)),
  )
  const groups = groupByDomain(shown)
  const chosen = cats.find((c) => c.name === selected)

  function pickDomain(e) {
    setDomain(e.target.value)
    setSelected('')
  }
  function pickRole(e) {
    setSelected(e.target.value)
    const c = cats.find((x) => x.name === e.target.value)
    if (c) {
      setJd(c.jd_text)
      setDomain(c.domain || '')
    }
  }

  async function analyze(e) {
    e.preventDefault()
    setError('')
    if (!file) {
      setError('Please upload your resume (PDF, DOCX or TXT).')
      return
    }
    setBusy(true)
    try {
      const res = await api.analyzeResume(file, { jd, role: selected, domain })
      setOut(res)
      api
        .resumeHistory()
        .then(setHistory)
        .catch(() => {})
      if (res.result) onAnalyzed(res.result.matched_skills, res.result.missing_skills, res.level)
      else onAnalyzed(res.resume_skills, [], res.level)
    } catch (err) {
      setError(err.message)
      setOut(null)
    } finally {
      setBusy(false)
    }
  }

  const r = out && out.result
  const fits = out ? out.suggested_roles.filter((x) => x.match >= 20) : []
  return (
    <section>
      <h2>📄 Resume Analyzer</h2>
      <HintBox page="resume" />
      <p className="muted">
        Upload your resume to get a resume score. Choosing a job domain, role or description is optional: add one to
        also see how well you match it.
      </p>
      <form onSubmit={analyze} className="card">
        <label>
          Upload resume (PDF / DOCX / TXT)
          <input
            type="file"
            accept=".pdf,.docx,.txt"
            onChange={(e) => setFile(e.target.files[0] || null)}
            aria-label="Resume file"
          />
        </label>
        <div className="card flat">
          <strong>🎯 Target job (optional)</strong>
          <p className="muted small">
            {cats.length} roles in {domains.length} domains. Leave everything empty to get only your resume score. A
            pasted job description is used first, then the role, then the domain.
          </p>
          <div className="grid2">
            <label>
              Job domain
              <select value={domain} onChange={pickDomain} aria-label="Job domain">
                <option value="">— any / not chosen —</option>
                {domains.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Search roles
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="e.g. cloud, tester, android, data…"
                aria-label="Search job roles"
              />
            </label>
          </div>
          <label>
            Job role
            <select value={selected} onChange={pickRole} aria-label="Job role template">
              <option value="">— not chosen —</option>
              {groups.map(([d, items]) => (
                <optgroup key={d} label={d}>
                  {items.map((c) => (
                    <option key={c.id} value={c.name}>
                      {c.name}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
          {q && !shown.length ? (
            <p className="muted small">No role matches “{search}”. You can still paste any job description below.</p>
          ) : null}
          {chosen && chosen.interview_role && onStartInterview ? (
            <button type="button" onClick={() => onStartInterview(chosen.interview_role)}>
              🎤 Practice a mock interview for {chosen.name}
            </button>
          ) : null}
          <label>
            Job description (optional)
            <textarea
              rows={5}
              value={jd}
              onChange={(e) => setJd(e.target.value)}
              placeholder="Paste the job description you're targeting, or leave empty…"
            />
          </label>
        </div>
        <Alert>{error}</Alert>
        <button className="primary" disabled={busy}>
          {busy ? 'Analyzing…' : 'Analyze Resume'}
        </button>
      </form>

      {out ? (
        <div className="results">
          <Alert kind="success">Analysis complete! Your Mock Interview can now target your skills.</Alert>
          <ScoreSection rs={out.resume_score} />

          <div className="card" data-testid="resume-progress">
            <h4>📈 Your progress</h4>
            {out.history && out.history.delta !== null && out.history.delta !== undefined ? (
              <p>
                {out.history.delta > 0
                  ? `⬆️ +${out.history.delta}`
                  : out.history.delta < 0
                    ? `⬇️ ${out.history.delta}`
                    : '➡️ No change'}{' '}
                since your last analysis ({out.history.previous_score} → {out.resume_score.score}).
              </p>
            ) : (
              <p className="muted">
                This is your first saved analysis. Fix the items above and analyze again to see your progress.
              </p>
            )}
            {history.length >= 2 ? (
              <LineChart title="Resume score history" series={{ 'Resume score': history.map((h) => h.score) }} />
            ) : null}
            <div className="row">
              {out.history && out.history.id ? (
                <button
                  type="button"
                  onClick={() =>
                    downloadPdf(`/api/resume/history/${out.history.id}/report.pdf`, 'resume_report.pdf').catch((e) =>
                      setError(e.message),
                    )
                  }
                >
                  📄 Download PDF report
                </button>
              ) : null}
            </div>
          </div>

          {out.ats_preview ? (
            <AtsPreview
              ats={out.ats_preview}
              jobSkills={r ? [...r.matched_skills, ...r.missing_skills] : []}
              matched={r ? r.matched_skills : []}
            />
          ) : null}

          {out.bullet_tips && out.bullet_tips.length ? (
            <div className="card" data-testid="bullet-tips">
              <h4>✍️ Bullet points to rewrite</h4>
              <p className="muted small">
                Patterns only. Use your own real numbers and facts: never write something you did not do.
              </p>
              {out.bullet_tips.map((b, i) => (
                <div key={i} className="tip">
                  <p>
                    <strong>“{b.line}”</strong>
                  </p>
                  <ul>
                    {b.issues.map((x) => (
                      <li key={x} className="small">
                        {x}
                      </li>
                    ))}
                  </ul>
                  <p className="small">Pattern: {b.example}</p>
                </div>
              ))}
              {aiOn ? (
                <button type="button" onClick={aiRewrite}>
                  ✨ Ask the AI coach (optional)
                </button>
              ) : null}
              {aiText ? (
                <div className="alert info">
                  <span style={{ whiteSpace: 'pre-wrap' }}>{aiText}</span>
                </div>
              ) : null}
            </div>
          ) : null}

          {r ? (
            <div className="card" data-testid="job-match">
              <h3>
                🎯 Job match: {out.target.label} <span className="muted small">({out.target.source})</span>
              </h3>
              {r.warning ? <Alert kind="warn">{r.warning}</Alert> : null}
              <div className="metrics">
                <Metric label="Overall Match Score" value={`${r.final_score}%`} />
                <Metric label="Skill Overlap" value={`${r.skill_overlap_score}%`} />
                <Metric label="Text Similarity" value={`${r.text_match_score}%`} hint="calibrated" />
              </div>
              <Bar label="Match" value={r.final_score} />
              <div className="grid2">
                <div>
                  <h4>✅ Matched skills</h4>
                  <p>{r.matched_skills.join(', ') || 'None found'}</p>
                  <h4>⚠️ Missing skills</h4>
                  <p>{r.missing_skills.join(', ') || 'None. Great coverage!'}</p>
                </div>
                <div>
                  <h4>➕ Extra skills</h4>
                  <p>{r.extra_skills.join(', ') || '—'}</p>
                  {r.soft_skills_in_job && r.soft_skills_in_job.length ? (
                    <p className="muted small">
                      The job also mentions {r.soft_skills_in_job.join(', ')}. Soft skills are not counted in the score:
                      show them through your projects.
                    </p>
                  ) : null}
                </div>
              </div>
              {r.missing_skills.length ? (
                <div>
                  <h4>📚 Learning resources for your missing skills</h4>
                  <Resources
                    items={Object.entries(out.resources).map(([topic, resources]) => ({ topic, resources }))}
                  />
                </div>
              ) : null}
            </div>
          ) : (
            <Alert kind="info">
              No target chosen, so only your resume score is shown. Pick a job domain, role or paste a job description
              above to also see a job match score.
            </Alert>
          )}

          <div className="card" data-testid="suggested-roles">
            <h3>💼 Roles that fit your resume</h3>
            {fits.length ? (
              <ul className="fits">
                {fits.map((x) => (
                  <li key={x.role}>
                    <strong>{x.role}</strong> <span className="muted small">({x.domain})</span>: {x.match}% of its
                    skills
                    {x.missing.length ? (
                      <span className="muted small"> · to add: {x.missing.slice(0, 4).join(', ')}</span>
                    ) : null}
                    {x.interview_role && onStartInterview ? (
                      <>
                        {' '}
                        <button type="button" className="link" onClick={() => onStartInterview(x.interview_role)}>
                          Practice interview
                        </button>
                      </>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">
                No role matches 20% or more yet. Add more of your real skills to the resume to see suggestions.
              </p>
            )}
          </div>

          <div className="grid2">
            <div className="card">
              <h4>🗂️ Your skills by category</h4>
              {Object.entries(out.skills_by_category).map(([c, s]) => (
                <p key={c}>
                  <strong>{c}:</strong> {s.join(', ')}
                </p>
              ))}
              {!Object.keys(out.skills_by_category).length ? <p className="muted">No known skills detected.</p> : null}
            </div>
            <div className="card">
              <h4>🎓 Education &amp; background</h4>
              <p>
                <strong>Degrees:</strong> {out.profile.degrees.join(', ') || '—'}
              </p>
              <p>
                <strong>CGPA:</strong> {out.profile.cgpa ?? '—'}
              </p>
              <p>
                <strong>Institutions / companies:</strong> {out.profile.organizations.join(', ') || '—'}
              </p>
              <p>
                <strong>Experience level:</strong> {out.level}{' '}
                <span className="muted small">
                  (because {out.level_reason}; the mock interview starts with{' '}
                  {out.level === 'experienced' ? 'harder' : 'easier'} questions)
                </span>
              </p>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  )
}
