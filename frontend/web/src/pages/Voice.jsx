import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { Alert } from '../components/ui'

const Recognition = () => window.SpeechRecognition || window.webkitSpeechRecognition

export default function Voice() {
  const [roles, setRoles] = useState([])
  const [role, setRole] = useState('')
  const [qs, setQs] = useState([])
  const [i, setI] = useState(0)
  const [answers, setAnswers] = useState({})
  const [listening, setListening] = useState(false)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const rec = useRef(null)
  const [follow, setFollow] = useState('')
  const q = qs[i]
  const field = q ? (follow ? `${q.id}:follow` : q.id) : ''
  const asked = follow || q?.question

  const stop = () => {
    if (rec.current) {
      rec.current.onresult = null
      rec.current.onend = null
      rec.current.abort()
      rec.current = null
    }
    setListening(false)
  }
  const speak = (text) => {
    if (!window.speechSynthesis) return
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(new window.SpeechSynthesisUtterance(text))
  }
  useEffect(() => {
    api
      .roles()
      .then(setRoles)
      .catch((e) => setError(e.message))
  }, [])
  useEffect(() => {
    if (asked) speak(asked)
  }, [asked])
  useEffect(
    () => () => {
      stop()
      window.speechSynthesis?.cancel()
    },
    [],
  )

  function listen() {
    window.speechSynthesis?.cancel()
    const R = Recognition()
    const r = new R()
    r.lang = 'en-IN'
    r.continuous = true
    r.interimResults = false
    r.onresult = (e) => {
      let heard = ''
      for (let n = e.resultIndex; n < e.results.length; n += 1)
        if (e.results[n].isFinal) heard += e.results[n][0].transcript + ' '
      if (heard) setAnswers((a) => ({ ...a, [field]: (a[field] || '') + heard }))
    }
    r.onerror = (e) => setError(`Microphone: ${e.error}. You can type your answer.`)
    r.onend = () => setListening(false)
    try {
      r.start()
      rec.current = r
      setListening(true)
      setError('')
    } catch {
      setError('Could not start the microphone. You can type your answer.')
    }
  }
  async function start() {
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const r = await api.startInterview({ role, num_questions: 3 })
      setAnswers({})
      setFollow('')
      setI(0)
      setQs(r.questions)
    } catch (e) {
      setError(e.message)
    }
    setBusy(false)
  }
  async function next() {
    stop()
    setBusy(true)
    setError('')
    if (!follow && (answers[q.id] || '').trim()) {
      try {
        const f = await api.followUp({ id: q.id, answer: answers[q.id] })
        if (f.question) {
          setFollow(f.question)
          setBusy(false)
          return
        }
      } catch {
        /* a missing follow-up must not block the interview */
      }
    }
    setFollow('')
    if (i + 1 < qs.length) {
      setI(i + 1)
      setBusy(false)
      return
    }
    try {
      setResult(
        await api.submitInterview({
          role,
          answers: qs.map((x) => ({
            id: x.id,
            answer: [answers[x.id], answers[`${x.id}:follow`]].filter(Boolean).join(' '),
          })),
        }),
      )
      setQs([])
    } catch (e) {
      setError(e.message)
    }
    setBusy(false)
  }

  return (
    <section>
      <h2>🎙️ Voice Interview</h2>
      <p className="muted">
        The question is read aloud and your speech is typed for you. Your browser may send the audio to its own speech
        service. Works best in Chrome; you can always type.
      </p>
      <Alert>{error}</Alert>
      {!q ? (
        <div className="card">
          <label>
            Role
            <select value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="">Choose…</option>
              {roles.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
          <button className="primary" disabled={!role || busy} onClick={start}>
            Start voice interview
          </button>
        </div>
      ) : (
        <div className="card">
          <p>
            <b>{follow ? 'Follow-up' : `Question ${i + 1} of ${qs.length}`}:</b> {asked}
          </p>
          <label>
            Your answer
            <textarea
              rows={6}
              value={answers[field] || ''}
              onChange={(e) => setAnswers({ ...answers, [field]: e.target.value })}
            />
          </label>
          <div className="row">
            <button onClick={() => speak(asked)}>Repeat question</button>
            {Recognition() ? (
              <button onClick={listening ? stop : listen}>{listening ? 'Stop listening' : 'Speak answer'}</button>
            ) : null}
            <button className="primary" disabled={busy} onClick={next}>
              {i + 1 < qs.length || (!follow && (answers[q.id] || '').trim()) ? 'Next' : 'Finish'}
            </button>
          </div>
        </div>
      )}
      {result ? (
        <div className="card">
          <h3>Score: {result.summary.avg_overall_score}%</h3>
          {result.evaluations.map((ev, n) => (
            <div key={n}>
              <p>
                <b>{ev.question}</b> ({ev.overall_score}%)
              </p>
              <ul>
                {ev.feedback.slice(0, 3).map((f) => (
                  <li key={f}>{f}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      ) : null}
    </section>
  )
}
