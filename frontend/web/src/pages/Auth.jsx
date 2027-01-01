import EmailReset from './EmailReset'
import { useState } from 'react'
import { api, setToken } from '../api'
import { Alert } from '../components/ui'

function RecoveryCode({ code, onContinue, label = 'Continue' }) {
  const [saved, setSaved] = useState(false)
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
    } catch {
      /* clipboard blocked */
    }
  }
  return (
    <div className="card" data-testid="recovery-code">
      <h2>🔑 Save your recovery code</h2>
      <p>
        If you forget your password, this code is the <strong>only way</strong> to reset it (the app does not need your
        email). It is shown once.
      </p>
      <p className="code">{code}</p>
      <div className="row">
        <button type="button" onClick={copy}>
          {copied ? 'Copied ✓' : 'Copy code'}
        </button>
      </div>
      <label className="inline">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} /> I have saved my recovery
        code
      </label>
      <button className="primary" disabled={!saved} onClick={onContinue}>
        {label}
      </button>
    </div>
  )
}

export default function Auth({ onLogin }) {
  const [pending, setPending] = useState(null) // {user, code} right after registering
  const [reset, setReset] = useState({ username: '', code: '', password: '' })
  const [resetDone, setResetDone] = useState('')
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ username: '', password: '', confirm: '', email: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  async function submit(e) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      const res =
        mode === 'forgot'
          ? null
          : mode === 'login'
            ? await api.login({ username: form.username, password: form.password })
            : await api.register(form)
      if (mode === 'forgot') {
        const r = await api.resetPassword({
          username: form.username,
          recovery_code: reset.code,
          new_password: reset.password,
        })
        setResetDone(r.recovery_code)
        return
      }
      setToken(res.token)
      if (mode === 'register' && res.recovery_code) {
        setPending({ user: res.user, code: res.recovery_code })
        return
      }
      onLogin(res.user)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (pending)
    return (
      <main className="auth-wrap">
        <h1>🎯 InterviewAI Pro</h1>
        <RecoveryCode code={pending.code} onContinue={() => onLogin(pending.user)} label="Continue to the app" />
      </main>
    )
  if (resetDone)
    return (
      <main className="auth-wrap">
        <h1>🎯 InterviewAI Pro</h1>
        <Alert kind="success">Password changed. You can log in now.</Alert>
        <RecoveryCode
          code={resetDone}
          label="Back to login"
          onContinue={() => {
            setResetDone('')
            setMode('login')
            setReset({ username: '', code: '', password: '' })
          }}
        />
      </main>
    )
  return (
    <main className="auth-wrap">
      <h1>🎯 InterviewAI Pro</h1>
      <p className="muted">Personalized Mock Interviews, Resume Analysis &amp; AI-Powered Practice</p>
      <div className="tabs" role="tablist">
        <button
          role="tab"
          aria-selected={mode === 'login'}
          className={mode === 'login' ? 'on' : ''}
          onClick={() => setMode('login')}
        >
          Login
        </button>
        {mode === 'forgot' ? (
          <button role="tab" aria-selected className="on">
            Reset password
          </button>
        ) : null}
        <button
          role="tab"
          aria-selected={mode === 'register'}
          className={mode === 'register' ? 'on' : ''}
          onClick={() => setMode('register')}
        >
          Register
        </button>
      </div>
      <form onSubmit={submit} className="card">
        <label>
          {mode === 'login' ? 'Username or email' : 'Username'}
          <input value={form.username} onChange={set('username')} autoComplete="username" required />
        </label>
        {mode === 'register' ? (
          <label>
            Email
            <input value={form.email} onChange={set('email')} type="email" autoComplete="email" required />
          </label>
        ) : null}
        {mode === 'forgot' ? (
          <div>
            <label>
              Recovery code
              <input
                value={reset.code}
                onChange={(e) => setReset({ ...reset, code: e.target.value })}
                placeholder="XXXX-XXXX-XXXX"
                autoComplete="off"
                required
              />
            </label>
            <label>
              New password
              <input
                value={reset.password}
                onChange={(e) => setReset({ ...reset, password: e.target.value })}
                type="password"
                autoComplete="new-password"
                required
              />
            </label>
            <p className="muted small">
              The recovery code was shown when you registered. Min 8 characters, letters and numbers.
            </p>
          </div>
        ) : null}
        {mode === 'register' ? (
          <p className="muted small">
            Your guide or faculty can see your progress numbers (scores and last activity). They never see your answers,
            resume text or e-mail.
          </p>
        ) : null}
        {mode !== 'forgot' ? (
          <label>
            Password
            <input
              value={form.password}
              onChange={set('password')}
              type="password"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              required
            />
          </label>
        ) : null}
        {mode === 'register' ? (
          <label>
            Confirm password
            <input value={form.confirm} onChange={set('confirm')} type="password" required />
          </label>
        ) : null}
        {mode === 'register' ? <p className="muted small">Min 8 characters, letters and numbers.</p> : null}
        <Alert>{error}</Alert>
        <button className="primary" disabled={busy}>
          {mode === 'login' ? 'Login' : mode === 'forgot' ? 'Reset password' : 'Create account'}
        </button>
        {mode === 'login' ? (
          <button type="button" className="link" onClick={() => setMode('forgot')}>
            Forgot password?
          </button>
        ) : null}
        {mode === 'forgot' ? (
          <button type="button" className="link" onClick={() => setMode('login')}>
            Back to login
          </button>
        ) : null}
      </form>
      {mode === 'forgot' ? <EmailReset /> : null}
    </main>
  )
}
