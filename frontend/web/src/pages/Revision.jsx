import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { Alert, Metric } from '../components/ui'
import { Dictate, SpeakButton } from '../components/Media'
import HintBox from '../components/Hints'

const STATUS_TEXT = {
  queued: 'Added to your revision list. It comes back tomorrow.',
  scheduled: (d) => `Next review in ${d} day${d === 1 ? '' : 's'}.`,
  mastered: '🎓 Mastered! This question leaves your revision list.',
  ignored: 'Good answer.',
}

export default function Revision() {
  const [data, setData] = useState(null)
  const [answers, setAnswers] = useState({})
  const [results, setResults] = useState({})
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [aiOn, setAiOn] = useState(false)
  const [ai, setAi] = useState({})

  const load = useCallback(
    () =>
      api
        .revision()
        .then(setData)
        .catch((e) => setError(e.message)),
    [],
  )
  useEffect(() => {
    load()
    api
      .capabilities()
      .then((c) => setAiOn(!!c.ai_coach))
      .catch(() => {})
  }, [load])

  async function check(q) {
    setError('')
    setBusy(q.id)
    try {
      const r = await api.revisionAnswer({ id: q.id, answer: answers[q.id] || '' })
      setResults((x) => ({ ...x, [q.id]: r }))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy('')
    }
  }
  async function coach(q) {
    setError('')
    try {
      const r = await api.aiCoach({
        kind: 'answer',
        question: q.question,
        answer: answers[q.id] || '',
        role: q.role || '',
      })
      setAi((x) => ({ ...x, [q.id]: r.text }))
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <section>
      <h2>🔁 Revision</h2>
      <HintBox page="revision" />
      <Alert>{error}</Alert>
      {data ? (
        <div>
          <div className="metrics">
            <Metric label="Due now" value={data.counts.due} />
            <Metric label="In your revision list" value={data.counts.total} />
          </div>
          {!data.items.length ? (
            <p className="muted" data-testid="revision-empty">
              {data.counts.total
                ? 'Nothing is due right now. Come back later.'
                : 'Your revision list is empty. Questions you answer badly in a mock interview are added here automatically.'}
            </p>
          ) : null}
          {data.items.map((q) => {
            const r = results[q.id]
            return (
              <div className="card" key={q.id}>
                <p>
                  <strong>
                    [{q.type} · {q.difficulty}] {q.question}
                  </strong>
                </p>
                <p className="muted small">Last score: {Math.round(q.last_score ?? 0)}%</p>
                <SpeakButton text={q.question} />
                <textarea
                  rows={4}
                  aria-label={`Your answer to ${q.id}`}
                  placeholder="Type your answer from memory…"
                  value={answers[q.id] || ''}
                  onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
                  disabled={!!r}
                />
                {!r ? (
                  <div className="row">
                    <button className="primary" onClick={() => check(q)} disabled={busy === q.id}>
                      {busy === q.id ? 'Checking…' : 'Check my answer'}
                    </button>
                    <Dictate
                      onText={(t) => setAnswers((a) => ({ ...a, [q.id]: ((a[q.id] || '') + ' ' + t).trim() }))}
                    />
                    {aiOn ? (
                      <button type="button" onClick={() => coach(q)}>
                        ✨ AI tips (optional)
                      </button>
                    ) : null}
                  </div>
                ) : (
                  <div>
                    <Alert kind={r.evaluation.overall_score >= 75 ? 'success' : 'warn'}>
                      Score: {r.evaluation.overall_score}%.{' '}
                      {typeof STATUS_TEXT[r.revision.status] === 'function'
                        ? STATUS_TEXT.scheduled(r.revision.next_in_days)
                        : STATUS_TEXT[r.revision.status]}
                    </Alert>
                    {[]
                      .concat(r.evaluation.feedback || [])
                      .slice(0, 4)
                      .map((f, i) => (
                        <p key={i} className="small">
                          • {f}
                        </p>
                      ))}
                    <p>
                      <strong>Model answer:</strong> {r.model_answer}
                    </p>
                  </div>
                )}
                {ai[q.id] ? (
                  <div className="alert info">
                    <strong>✨ AI tips:</strong> <span style={{ whiteSpace: 'pre-wrap' }}>{ai[q.id]}</span>
                  </div>
                ) : null}
              </div>
            )
          })}
          {data.items.length && Object.keys(results).length === data.items.length ? (
            <button
              onClick={() => {
                setResults({})
                setAnswers({})
                load()
              }}
            >
              🔄 Load next questions
            </button>
          ) : null}
        </div>
      ) : (
        <p className="muted">Loading…</p>
      )}
    </section>
  )
}
