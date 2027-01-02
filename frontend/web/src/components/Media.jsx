import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { startRecording } from '../audio'
import { Alert } from './ui'

function micErrorMessage(err) {
  const name = (err && err.name) || ''
  if (typeof window !== 'undefined' && window.isSecureContext === false)
    return 'The browser only allows the microphone on a secure page: open the app as http://localhost or over https.'
  if (name === 'NotAllowedError' || name === 'SecurityError')
    return 'Microphone permission was blocked. Click the lock icon in the address bar, choose Allow, then press Record again.'
  if (name === 'NotFoundError') return 'No microphone was found. Plug one in or type your answer instead.'
  if (name === 'NotReadableError')
    return 'The microphone is busy. Close other apps that use it, then press Record again.'
  return 'Could not access the microphone. Check the browser permission, or type your answer instead.'
}

// Types the words with the browser's speech service while recording (used when the server has no offline engine).
function listenAlong() {
  const Rec = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null
  if (!Rec) return null
  const r = new Rec()
  r.lang = 'en-IN'
  r.continuous = true
  r.interimResults = false
  let text = ''
  let over = false
  let done = () => {}
  r.onresult = (e) => {
    for (let i = e.resultIndex; i < e.results.length; i += 1) text += ' ' + e.results[i][0].transcript
  }
  r.onerror = () => {}
  r.onend = () => {
    over = true
    done()
  }
  try {
    r.start()
  } catch {
    return null
  }
  return {
    abort: () => r.abort(),
    // Waits briefly for the last words to arrive.
    finish: () =>
      new Promise((resolve) => {
        done = () => resolve(text.trim())
        if (over) return done()
        setTimeout(done, 3000)
        r.stop()
      }),
  }
}

// Record a voice answer -> transcript (offline speech engine) + delivery metrics.
// Pressing "Record answer" is the consent: the browser also asks for permission.
export function VoiceRecorder({ available, onResult }) {
  const [rec, setRec] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const typing = useRef(null)
  const canType = typeof window !== 'undefined' && Boolean(window.SpeechRecognition || window.webkitSpeechRecognition)
  useEffect(() => () => typing.current?.abort(), [])

  async function start() {
    setError('')
    setNote('')
    try {
      setRec(await startRecording())
      typing.current = available ? null : listenAlong()
    } catch (e) {
      setError(micErrorMessage(e))
    }
  }
  async function stop() {
    setBusy(true)
    try {
      const wav = await rec.stop()
      setRec(null)
      const res = await api.transcribe(wav)
      const heard = typing.current ? await typing.current.finish() : ''
      typing.current = null
      const text = res.text || heard
      if (text)
        setNote('✅ Transcribed. Please read the text in the answer box and fix any mistakes before you submit.')
      else if (!available && res.speech)
        setNote('✅ Your delivery (pace, pauses, volume) was analysed. No words were picked up, so type your answer.')
      else setError(res.error || 'No words were picked up. Please try again or type your answer.')
      onResult({ ...res, text: text || null })
    } catch (e) {
      typing.current?.abort()
      setError(e.message || 'Recording failed.')
      setRec(null)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="voice">
      <div className="row">
        {rec ? (
          <button type="button" onClick={stop} disabled={busy}>
            ⏹ Stop &amp; analyse
          </button>
        ) : (
          <button type="button" onClick={start} disabled={busy}>
            🎙️ Record answer
          </button>
        )}
        {rec ? <span className="muted">🔴 Recording… speak now</span> : null}
        {busy ? <span className="muted">Analysing…</span> : null}
      </div>
      <p className="muted small">
        Optional. Pressing Record uses your microphone (you consent to this); the audio is analysed and not stored. You
        can always type instead.
      </p>
      {!available ? (
        <p className="muted small">
          {canType
            ? 'While recording, your browser also types your words, and sends the audio to its speech service (Google in Chrome).'
            : 'This browser cannot type your speech. Your delivery is still analysed, and you can type the answer.'}
        </p>
      ) : null}
      {note ? <p className="small">{note}</p> : null}
      <Alert kind="warn">{error}</Alert>
    </div>
  )
}

// Read a question aloud with the browser's own text-to-speech (nothing is sent anywhere).
export function SpeakButton({ text }) {
  if (typeof window === 'undefined' || !window.speechSynthesis) return null
  const speak = () => {
    window.speechSynthesis.cancel()
    const u = new SpeechSynthesisUtterance(text)
    u.lang = 'en-IN'
    u.rate = 0.95
    window.speechSynthesis.speak(u)
  }
  return (
    <button type="button" className="link" onClick={speak} aria-label="Read the question aloud">
      🔊 Read question aloud
    </button>
  )
}

// OPTIONAL dictation with the browser's speech recognition (Chrome / Edge). Unlike the offline recorder above, the
// browser sends the audio to its vendor's servers (Google in Chrome), so it is clearly labelled and off until clicked.
export function Dictate({ onText }) {
  const [on, setOn] = useState(false)
  const [err, setErr] = useState('')
  const recRef = useRef(null)
  const Rec = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null
  if (!Rec) return null
  const start = () => {
    setErr('')
    const r = new Rec()
    r.lang = 'en-IN'
    r.interimResults = false
    r.continuous = true
    r.onresult = (e) => {
      const t = Array.from(e.results)
        .slice(e.resultIndex)
        .map((x) => x[0].transcript)
        .join(' ')
      if (t.trim()) onText(t.trim())
    }
    r.onerror = (e) => {
      setOn(false)
      setErr(e.error === 'not-allowed' ? 'Microphone permission was blocked.' : 'Dictation stopped: ' + e.error)
    }
    r.onend = () => setOn(false)
    r.start()
    setOn(true)
    recRef.current = r
  }
  const stop = () => {
    if (recRef.current) recRef.current.stop()
    setOn(false)
  }
  return (
    <span>
      {on ? (
        <button type="button" onClick={stop}>
          ⏹ Stop dictation
        </button>
      ) : (
        <button
          type="button"
          onClick={start}
          title="Uses your browser's speech service. Audio is sent to the browser vendor."
        >
          🗣️ Dictate (browser)
        </button>
      )}
      <span className="muted small">
        {' '}
        More accurate, but your browser sends the audio to its speech service (Google in Chrome).
      </span>
      {err ? <span className="small"> {err}</span> : null}
    </span>
  )
}
