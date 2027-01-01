import { useEffect, useState } from 'react'
import { api } from '../api'
import { Alert } from './ui'

const DEFAULTS = { feedback_detail: 'detailed', pace: 'standard', pressure_seconds: 120 }

// The user's saved practice preferences (feedback detail, learning pace, time limit in pressure mode).
export function usePreferences() {
  const [prefs, setPrefs] = useState(DEFAULTS)
  useEffect(() => {
    api
      .preferences()
      .then(setPrefs)
      .catch(() => {})
  }, [])
  return [prefs, setPrefs]
}

export const trimFeedback = (list, prefs) => (prefs.feedback_detail === 'concise' ? list.slice(0, 3) : list)

export function PreferencesCard() {
  const [prefs, setPrefs] = usePreferences()
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  async function save() {
    setMsg('')
    setError('')
    try {
      setPrefs(await api.savePreferences(prefs))
      setMsg('Preferences saved.')
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <div className="card" data-testid="preferences-card">
      <h4>⚙️ Practice preferences</h4>
      <div className="grid4">
        <label>
          Feedback detail
          <select
            value={prefs.feedback_detail}
            onChange={(e) => setPrefs({ ...prefs, feedback_detail: e.target.value })}
          >
            <option value="detailed">Detailed (all points)</option>
            <option value="concise">Concise (top 3 points)</option>
          </select>
        </label>
        <label>
          Learning pace
          <select value={prefs.pace} onChange={(e) => setPrefs({ ...prefs, pace: e.target.value })}>
            <option value="gentle">Gentle (level changes slowly)</option>
            <option value="standard">Standard</option>
            <option value="fast">Fast (level reacts quickly)</option>
          </select>
        </label>
        <label>
          Pressure mode time limit (seconds)
          <input
            type="number"
            min="30"
            max="600"
            value={prefs.pressure_seconds}
            onChange={(e) => setPrefs({ ...prefs, pressure_seconds: Number(e.target.value) })}
          />
        </label>
      </div>
      <button onClick={save}>Save preferences</button>
      {msg ? <Alert kind="success">{msg}</Alert> : null}
      <Alert>{error}</Alert>
    </div>
  )
}
