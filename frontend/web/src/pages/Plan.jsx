import { useEffect, useState } from 'react'
import { api, downloadPdf } from '../api'
import { Alert } from '../components/ui'

export default function Plan() {
  const [days, setDays] = useState([])
  const [error, setError] = useState('')
  useEffect(() => {
    api
      .studyPlan()
      .then(setDays)
      .catch((e) => setError(e.message))
  }, [])
  return (
    <section>
      <h2>🗓️ 14-day study plan</h2>
      <p className="muted">Built from the concepts you missed in mock interviews. It starts today.</p>
      <Alert>{error}</Alert>
      <button onClick={() => downloadPdf('/api/study-plan.ics', 'study_plan.ics').catch((e) => setError(e.message))}>
        Add to calendar (.ics)
      </button>
      <ol>
        {days.map((d) => (
          <li key={d.day}>
            <b>{d.date}</b>: {d.task}
          </li>
        ))}
      </ol>
    </section>
  )
}
