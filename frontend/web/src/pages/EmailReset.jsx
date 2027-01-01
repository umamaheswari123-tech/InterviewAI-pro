import { useEffect, useState } from 'react'
import { api } from '../api'
import { Alert } from '../components/ui'

// Shown under "Forgot password" only when the server has email set up.
export default function EmailReset() {
  const [on, setOn] = useState(false)
  const [v, setV] = useState({ identifier: '', code: '', new_password: '' })
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setV({ ...v, [k]: e.target.value })
  useEffect(() => {
    api
      .emailResetStatus()
      .then((r) => setOn(Boolean(r && r.enabled)))
      .catch(() => setOn(false))
  }, [])
  if (!on) return null

  async function run(fn) {
    setBusy(true)
    setError('')
    setMsg('')
    try {
      await fn()
    } catch (e) {
      setError(e.message)
    }
    setBusy(false)
  }
  const send = () => run(async () => setMsg((await api.emailResetRequest({ identifier: v.identifier })).message))
  const reset = (e) => {
    e.preventDefault()
    run(async () => {
      await api.emailResetConfirm(v)
      setMsg('Password changed. Go back to login.')
      setV({ identifier: '', code: '', new_password: '' })
    })
  }
  return (
    <form className="card" onSubmit={reset}>
      <h3>Or reset by email</h3>
      <label>
        Your username or email
        <input value={v.identifier} onChange={set('identifier')} required />
      </label>
      <button type="button" disabled={busy || !v.identifier.trim()} onClick={send}>
        Email me a code
      </button>
      <label>
        Code from email
        <input value={v.code} onChange={set('code')} autoComplete="one-time-code" required />
      </label>
      <label>
        Choose a new password
        <input
          type="password"
          value={v.new_password}
          onChange={set('new_password')}
          autoComplete="new-password"
          required
        />
      </label>
      {msg ? <p className="muted">{msg}</p> : null}
      <Alert>{error}</Alert>
      <button className="primary" disabled={busy}>
        Reset with email code
      </button>
    </form>
  )
}
