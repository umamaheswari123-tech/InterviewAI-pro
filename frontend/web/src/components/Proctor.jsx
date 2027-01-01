import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { Alert, Metric } from './ui'

export const FRAME_INTERVAL_MS = 5000

const FLAG_TEXT = {
  no_face: 'No face detected: please stay in front of the camera.',
  multiple_faces: 'More than one face detected.',
  looking_away: 'Your head looks turned away from the screen.',
  head_down: 'Your head is low in the frame (looking down?).',
  face_off_center: 'You are far to one side of the frame.',
  face_too_far: 'You are too far from the camera.',
}

// Plain-language help for every way getUserMedia can fail.
export function cameraErrorMessage(err) {
  const name = (err && err.name) || ''
  if (typeof window !== 'undefined' && window.isSecureContext === false) {
    return 'The browser only allows the camera on a secure page. Open the app as http://localhost:8501 / http://localhost:5173 or over https, then try again.'
  }
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError' || name === 'SecurityError') {
    return 'Camera permission was blocked. Click the camera or lock icon in the address bar, choose Allow, then press Try again.'
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError' || name === 'OverconstrainedError') {
    return 'No camera was found. Plug in or enable a webcam, then press Try again. You can also continue without the camera.'
  }
  if (name === 'NotReadableError' || name === 'TrackStartError' || name === 'AbortError') {
    return 'The camera is busy. Close other apps that use it (Zoom, Teams, Meet, another tab), then press Try again.'
  }
  return 'Could not start the camera. Check the browser permission and press Try again, or continue without the camera.'
}

// Camera + continuous integrity monitoring.
//   enableCamera()  -> asks for the camera and shows a live preview (monitoring not running yet)
//   checkPosition() -> sends ONE frame so the user can see if they are centred and well lit
//   begin()         -> called when the interview starts: monitoring starts automatically if the camera is on
//   stop()          -> stops the camera and returns the integrity report the API expects
// Monitoring covers: one small JPEG frame every few seconds (analysed on the server, never stored) and
// browser events (tab switch, focus loss, leaving full screen, paste, copy).
export function useProctor() {
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const startedAt = useRef(0)
  const events = useRef([])
  const samples = useRef([])
  const frames = useRef(0)
  const inflight = useRef(false)
  const wasFullscreen = useRef(false)
  const [cameraOn, setCameraOn] = useState(false) // stream exists (preview visible)
  const [asking, setAsking] = useState(false) // waiting for the browser permission prompt
  const [active, setActive] = useState(false) // monitoring is running
  const [live, setLive] = useState({ severity: 'ok', message: 'Starting…' })
  const [eventCount, setEventCount] = useState(0)
  const [error, setError] = useState('')

  const log = useCallback((type) => {
    events.current.push({ type, t: Math.round(((Date.now() - startedAt.current) / 1000) * 10) / 10 })
    setEventCount(events.current.length)
  }, [])

  // ref callback: whichever <video> is on screen (setup card or interview panel) shows the same stream
  const attachVideo = useCallback((node) => {
    videoRef.current = node
    if (node && streamRef.current) {
      node.srcObject = streamRef.current
      const p = node.play && node.play()
      if (p && p.catch) p.catch(() => {})
    }
  }, [])

  const enableCamera = useCallback(async () => {
    setError('')
    if (streamRef.current) return true
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setError(cameraErrorMessage({ name: window.isSecureContext === false ? 'SecurityError' : 'NotFoundError' }))
      return false
    }
    setAsking(true)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } })
      streamRef.current = stream
      stream.getVideoTracks().forEach((t) => {
        t.onended = () => {
          if (startedAt.current) log('camera_stopped')
        }
      })
      setCameraOn(true)
      return true
    } catch (e) {
      setError(cameraErrorMessage(e))
      return false
    } finally {
      setAsking(false)
    }
  }, [log])

  const disableCamera = useCallback(() => {
    if (streamRef.current)
      streamRef.current.getTracks().forEach((t) => {
        t.onended = null
        t.stop()
      })
    streamRef.current = null
    setCameraOn(false)
    setActive(false)
    setError('')
  }, [])

  const grabFrame = useCallback(async () => {
    const v = videoRef.current
    if (!v || !v.videoWidth) return null
    const canvas = document.createElement('canvas')
    const scale = 320 / v.videoWidth
    canvas.width = 320
    canvas.height = Math.round(v.videoHeight * scale)
    canvas.getContext('2d').drawImage(v, 0, 0, canvas.width, canvas.height)
    return new Promise((res) => canvas.toBlob(res, 'image/jpeg', 0.7))
  }, [])

  // one frame, so the candidate can get their position right BEFORE the interview starts
  const checkPosition = useCallback(async () => {
    const blob = await grabFrame()
    if (!blob)
      return { severity: 'warning', message: 'The camera picture is not ready yet. Wait a second and try again.' }
    const r = await api.proctorFrame(blob)
    const flags = r.flags || []
    if (!flags.length)
      return { severity: 'ok', message: 'Looking good: your face is visible and centred. You are ready to start.' }
    return {
      severity: r.severity || 'warning',
      message: FLAG_TEXT[flags[0]] || r.message || 'Adjust your position and check again.',
    }
  }, [grabFrame])

  // start monitoring with the camera that is already on; returns true when monitoring is running
  const begin = useCallback(() => {
    events.current = []
    samples.current = []
    frames.current = 0
    setEventCount(0)
    if (!streamRef.current) return false
    startedAt.current = Date.now()
    setLive({ severity: 'ok', message: 'Monitoring started.' })
    setActive(true)
    return true
  }, [])

  // older entry point: turn the camera on (if needed) and start monitoring at once
  const start = useCallback(async () => {
    const ok = await enableCamera()
    return ok ? begin() : false
  }, [enableCamera, begin])

  // periodic frame analysis
  useEffect(() => {
    if (!active) return undefined
    const timer = setInterval(async () => {
      const v = videoRef.current
      if (inflight.current || !v || !v.videoWidth) return
      inflight.current = true
      try {
        const blob = await grabFrame()
        if (!blob) return
        const r = await api.proctorFrame(blob)
        frames.current += 1
        const m = r.metrics || { frontal: null }
        samples.current.push({
          t: Math.round(((Date.now() - startedAt.current) / 1000) * 10) / 10,
          frontal: m.frontal ?? null,
          cx: m.cx ?? null,
          cy: m.cy ?? null,
          size: m.size ?? null,
          smile: !!m.smile,
        })
        r.flags.forEach((f) => log(f))
        setLive({
          severity: r.severity,
          message: r.flags.length ? FLAG_TEXT[r.flags[0]] || r.message : 'Looking good.',
        })
      } catch (e) {
        setError(`Frame analysis failed: ${e.message}`)
      } finally {
        inflight.current = false
      }
    }, FRAME_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [active, log, grabFrame])

  // browser-side events
  useEffect(() => {
    if (!active) return undefined
    const onVisibility = () => {
      if (document.hidden) log('tab_switch')
    }
    const onBlur = () =>
      setTimeout(() => {
        if (!document.hidden) log('window_blur')
      }, 300)
    const onFullscreen = () => {
      if (document.fullscreenElement) wasFullscreen.current = true
      else if (wasFullscreen.current) {
        wasFullscreen.current = false
        log('fullscreen_exit')
      }
    }
    const onPaste = () => log('paste')
    const onCopy = () => log('copy')
    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('blur', onBlur)
    document.addEventListener('fullscreenchange', onFullscreen)
    document.addEventListener('paste', onPaste)
    document.addEventListener('copy', onCopy)
    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('blur', onBlur)
      document.removeEventListener('fullscreenchange', onFullscreen)
      document.removeEventListener('paste', onPaste)
      document.removeEventListener('copy', onCopy)
    }
  }, [active, log])

  // stop the camera and return the report the API expects
  const stop = useCallback(() => {
    const wasActive = active || (streamRef.current !== null && startedAt.current > 0)
    if (streamRef.current)
      streamRef.current.getTracks().forEach((t) => {
        t.onended = null
        t.stop()
      })
    streamRef.current = null
    setActive(false)
    setCameraOn(false)
    if (document.fullscreenElement && document.exitFullscreen) {
      wasFullscreen.current = false
      document.exitFullscreen().catch(() => {})
    }
    const monitored = wasActive && startedAt.current > 0
    const report = {
      monitored,
      frames_checked: frames.current,
      duration_s: monitored ? Math.round((Date.now() - startedAt.current) / 100) / 10 : 0,
      events: events.current.slice(0, 600),
      frames: samples.current.slice(0, 400),
    }
    startedAt.current = 0
    return report
  }, [active])

  useEffect(
    () => () => {
      if (streamRef.current) streamRef.current.getTracks().forEach((t) => t.stop())
    },
    [],
  )

  const goFullscreen = useCallback(() => {
    const el = document.documentElement
    if (el.requestFullscreen) el.requestFullscreen().catch(() => {})
  }, [])

  return {
    videoRef,
    attachVideo,
    cameraOn,
    asking,
    active,
    live,
    eventCount,
    error,
    start,
    begin,
    enableCamera,
    disableCamera,
    checkPosition,
    stop,
    goFullscreen,
  }
}

// Easy camera setup shown on the Mock and Adaptive interview setup screens.
export function CameraSetup({ proctor, available }) {
  const [pos, setPos] = useState(null)
  const [checking, setChecking] = useState(false)
  if (!available) {
    return (
      <Alert kind="warn">
        📷 Camera checking is not available on this server, so the interview runs without it. Everything else works
        normally.
      </Alert>
    )
  }
  async function check() {
    setChecking(true)
    setPos(null)
    try {
      setPos(await proctor.checkPosition())
    } catch (e) {
      setPos({ severity: 'error', message: `Position check failed: ${e.message}` })
    } finally {
      setChecking(false)
    }
  }
  const insecure = typeof window !== 'undefined' && window.isSecureContext === false
  return (
    <div className="card camera-setup" data-testid="camera-setup">
      <h3>📷 Camera (optional)</h3>
      {insecure ? (
        <Alert kind="warn">
          This page is not secure ({window.location.host}), so the browser blocks the camera and shows no permission
          pop-up. Open http://localhost:8000 instead, or use the https:// address after deployment.
        </Alert>
      ) : null}
      {!proctor.cameraOn ? (
        <div>
          <p className="muted small">
            Turn on your camera to get eye-contact, posture and integrity feedback. A small picture is analysed on the
            server every few seconds during the interview and never stored. By turning it on you consent to this. You
            can also skip the camera.
          </p>
          <button type="button" className="primary" onClick={proctor.enableCamera} disabled={proctor.asking}>
            {proctor.asking
              ? 'Waiting for permission… click Allow in your browser'
              : proctor.error
                ? '🔄 Try again'
                : '📷 Turn on camera'}
          </button>
          {proctor.error ? <Alert kind="warn">{proctor.error}</Alert> : null}
        </div>
      ) : (
        <div>
          <Alert kind="success">Camera is ON. Monitoring starts automatically when you start the interview.</Alert>
          <video ref={proctor.attachVideo} className="video" muted playsInline aria-label="Camera preview" />
          <div className="row">
            <button type="button" onClick={check} disabled={checking}>
              {checking ? 'Checking…' : '✅ Check my position'}
            </button>
            <button type="button" onClick={proctor.disableCamera}>
              Turn off camera
            </button>
          </div>
          {pos ? (
            <Alert kind={pos.severity === 'ok' ? 'success' : pos.severity === 'error' ? 'error' : 'warn'}>
              {pos.message}
            </Alert>
          ) : null}
          <p className="muted small">
            Tip: sit about an arm's length away, face a light source, keep your face in the middle of the picture.
          </p>
        </div>
      )}
    </div>
  )
}

// Small live panel shown during the interview.
export function ProctorPanel({ proctor }) {
  if (!proctor.active) return proctor.error ? <Alert kind="warn">{proctor.error}</Alert> : null
  const kind = proctor.live.severity === 'ok' ? 'success' : proctor.live.severity === 'error' ? 'error' : 'warn'
  return (
    <div className="card proctor-panel">
      <div className="proctor-body">
        <video ref={proctor.attachVideo} className="video small" muted playsInline aria-label="Camera preview" />
        <div>
          <h4>🛡️ Integrity monitoring is ON</h4>
          <Alert kind={kind}>{proctor.live.message}</Alert>
          <p className="muted small">
            {proctor.eventCount} indicator(s) recorded so far. Frames are analysed on the server and never stored. Stay
            in frame, keep this tab open and type your own answers.
          </p>
          <button type="button" onClick={proctor.goFullscreen}>
            ⛶ Enter full screen (recommended)
          </button>
          <Alert kind="warn">{proctor.error}</Alert>
        </div>
      </div>
    </div>
  )
}

const RISK = { low: 'success', medium: 'warn', high: 'error', not_monitored: 'warn' }

// End-of-session integrity report.
export function IntegrityReport({ integrity }) {
  if (!integrity) return null
  if (!integrity.monitored) return <Alert kind="warn">🛡️ {integrity.message}</Alert>
  return (
    <div className="card" data-testid="integrity-report">
      <h4>🛡️ Integrity report</h4>
      <div className="metrics">
        <Metric label="Integrity score" value={`${integrity.score}/100`} />
        <Metric label="Risk" value={integrity.risk} />
        <Metric label="Frames checked" value={integrity.frames_checked} />
        <Metric label="Incidents" value={integrity.incident_count} />
      </div>
      <Alert kind={RISK[integrity.risk] || 'warn'}>
        {integrity.incident_count === 0
          ? 'No suspicious indicators were recorded.'
          : 'Indicators recorded during the interview:'}
      </Alert>
      {integrity.incident_count ? (
        <ul>
          {Object.entries(integrity.counts).map(([k, v]) => (
            <li key={k}>
              {v.label}: {v.incidents}
            </li>
          ))}
        </ul>
      ) : null}
      {integrity.timeline.length ? (
        <details>
          <summary>Timeline</summary>
          <ul>
            {integrity.timeline.map((e, i) => (
              <li key={i}>
                {e.label} at {e.start_s}s{e.end_s > e.start_s ? `–${e.end_s}s` : ''}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <p className="muted small">{integrity.message}</p>
    </div>
  )
}

// Non-verbal (body language) report built from the camera samples.
export function BodyLanguageReport({ report }) {
  if (!report) return null
  if (!report.available) return <Alert kind="warn">🧍 {report.message}</Alert>
  return (
    <div className="card" data-testid="body-language-report">
      <h4>🧍 Non-verbal communication</h4>
      <div className="metrics">
        <Metric label="Non-verbal score" value={`${report.non_verbal_score}/100`} />
        <Metric label="Screen contact" value={`${report.eye_contact_pct}%`} />
        <Metric label="Posture" value={report.posture_label} />
        <Metric label="Movement" value={report.movement_label} />
        <Metric label="Smile detected" value={`${report.smile_pct}%`} />
      </div>
      <ul>
        {report.tips.map((t, i) => (
          <li key={i}>{t}</li>
        ))}
      </ul>
      <p className="muted small">{report.note}</p>
    </div>
  )
}
