import { useCallback, useEffect, useState, useRef } from 'react'
import { api, getToken, setToken } from './api'
import Auth from './pages/Auth'
import Resume from './pages/Resume'
import Interview from './pages/Interview'
import Adaptive from './pages/Adaptive'
import { Aptitude, Coding } from './pages/Practice'
import Dashboard from './pages/Dashboard'
import Admin from './pages/Admin'
import Revision from './pages/Revision'
import TimedTest from './pages/TimedTest'
import Faculty from './pages/Faculty'
import Classes from './pages/Classes'
import Builder from './pages/Builder'
import Plan from './pages/Plan'
import Voice from './pages/Voice'
import Simulation from './pages/Simulation'
import HintBox from './components/Hints'
import { Expander } from './components/ui'

// Sidebar groups: Prepare -> Interview -> Progress (-> Admin)
const GROUPS = [
  [
    'Prepare',
    [
      ['resume', '📄 Resume Analyzer'],
      ['aptitude', '🧮 Aptitude Round'],
      ['timed', '⏱️ Timed Test'],
      ['coding', '💻 Coding Round'],
    ],
  ],
  [
    'Interview',
    [
      ['interview', '🎤 Mock Interview'],
      ['adaptive', '🎯 Adaptive Interview'],
      ['revision', '🔁 Revision'],
      ['simulation', '🏁 Placement Simulation'],
    ],
  ],
  [
    'Progress',
    [
      ['dashboard', '📊 Progress Dashboard'],
      ['account', '⚙️ My Account'],
    ],
  ],
]

const FEATURES = [
  ['resume', '📄', 'Resume Analyzer', 'Match your resume to 30+ job roles and see the skills you are missing.'],
  ['interview', '🎤', 'Mock Interview', 'Answer role-based technical and HR questions and get scored feedback.'],
  ['adaptive', '🎯', 'Adaptive Interview', 'Questions get harder or easier as your level changes.'],
  ['aptitude', '🧮', 'Aptitude Round', 'Quantitative, logical and verbal practice with instant grading.'],
  ['coding', '💻', 'Coding Round', 'Solve Python problems graded against test cases.'],
  ['timed', '⏱️', 'Timed Test', 'Countdown, question palette and negative marking, like a real online test.'],
  ['simulation', '🏁', 'Placement Simulation', 'Aptitude, technical and HR rounds in one go, with a readiness score.'],
  ['revision', '🔁', 'Revision', 'Weak questions come back at the right time until you master them.'],
  ['dashboard', '📊', 'Progress Dashboard', 'Score trends, weak topics, learning path and PDF reports.'],
]

function Home({ user, go }) {
  return (
    <section>
      <div className="hero">
        <h2>Welcome, {user.username}! 👋</h2>
        <p>Practise interviews, find your skill gaps and track your progress, all in one place.</p>
        <div className="row">
          <button className="primary" onClick={() => go('resume')}>
            📄 Start with my resume
          </button>
          <button onClick={() => go('interview')}>🎤 Go straight to a mock interview</button>
        </div>
      </div>

      <h3>Start here in 3 steps</h3>
      <div className="steps">
        <button className="step" onClick={() => go('resume')}>
          <span className="step-no">1</span>
          <strong>Analyze your resume</strong>
          <span className="muted small">Pick a job role and upload your resume.</span>
        </button>
        <button className="step" onClick={() => go('interview')}>
          <span className="step-no">2</span>
          <strong>Practise an interview</strong>
          <span className="muted small">Camera and voice are optional.</span>
        </button>
        <button className="step" onClick={() => go('dashboard')}>
          <span className="step-no">3</span>
          <strong>Check your progress</strong>
          <span className="muted small">See what to improve next.</span>
        </button>
      </div>

      <h3>Everything you can do</h3>
      <div className="cards-grid">
        {FEATURES.map(([id, icon, title, text]) => (
          <button key={id} className="feature-card" onClick={() => go(id)} aria-label={`Open ${title}`}>
            <span className="feature-icon">{icon}</span>
            <strong>{title}</strong>
            <span className="muted small">{text}</span>
          </button>
        ))}
      </div>

      <Expander title="How are my answers scored?">
        <p>
          Each answer is scored on relevance (TF-IDF similarity to a model answer), concept coverage, confidence,
          clarity and, for voice answers, communication (pace, pauses, volume). The overall score blends these.
        </p>
        <p>
          Resume matching blends skill overlap with TF-IDF text similarity. The scores are practice feedback, not a
          prediction of a real hiring decision.
        </p>
      </Expander>
      <Expander title="What does the camera do?">
        <p>
          If you turn the camera on, a small picture is analysed every few seconds for eye contact, posture and
          integrity indicators. Pictures are never stored. The camera is always optional.
        </p>
      </Expander>
    </section>
  )
}

export default function App() {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(false)
  const [page, setPage] = useState('home')
  const [presetRole, setPresetRole] = useState('')
  const mainRef = useRef(null)
  const [navOpen, setNavOpen] = useState(false)
  // A new page starts at its top; the menu keeps its own scroll position.
  useEffect(() => {
    if (mainRef.current) mainRef.current.scrollTop = 0
  }, [page])
  const [resumeCtx, setResumeCtx] = useState({ analyzed: false, matched: [], missing: [], level: '' })

  const logout = useCallback(() => {
    setToken(null)
    setUser(null)
    setPage('home')
    setResumeCtx({ analyzed: false, matched: [], missing: [], level: '' })
  }, [])

  useEffect(() => {
    if (!getToken()) {
      setReady(true)
      return
    }
    api
      .me()
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setReady(true))
  }, [])
  useEffect(() => {
    window.addEventListener('iai-logout', logout)
    return () => window.removeEventListener('iai-logout', logout)
  }, [logout])

  if (!ready) return <p className="muted pad">Loading…</p>
  if (!user)
    return (
      <Auth
        onLogin={(u) => {
          setUser(u)
          setPage('home')
        }}
      />
    )

  const extra = []
  extra.push([
    'Tools',
    [
      ['voice', '🎙️ Voice Interview'],
      ['builder', '📝 Resume Builder'],
      ['plan', '🗓️ Study Plan'],
    ],
  ])
  extra.push(['Class', [['classes', '🏫 Classes']]])
  if (user.role === 'admin' || user.role === 'faculty') extra.push(['Faculty', [['faculty', '👩‍🏫 Faculty view']]])
  if (user.role === 'admin') extra.push(['Admin', [['admin', '🛠️ Admin Panel']]])
  const groups = [...GROUPS, ...extra]
  const go = (id) => {
    setPage(id)
    setNavOpen(false)
  }
  const startInterviewFor = (role) => {
    setPresetRole(role)
    setPage('interview')
  }
  return (
    <div className="layout">
      <header className="mobilebar">
        <button type="button" aria-label="Open menu" aria-expanded={navOpen} onClick={() => setNavOpen((v) => !v)}>
          {navOpen ? '✕ Close' : '☰ Menu'}
        </button>
        <strong>🎯 InterviewAI Pro</strong>
      </header>
      <nav className={navOpen ? 'sidebar open' : 'sidebar'} aria-label="Main">
        <h1>🎯 InterviewAI Pro</h1>
        <p className="muted small">
          👤 <strong>{user.username}</strong> ({user.role})
        </p>
        <button className={page === 'home' ? 'nav on' : 'nav'} onClick={() => go('home')}>
          🏠 Home
        </button>
        {groups.map(([label, items]) => (
          <div key={label} className="nav-group" role="group" aria-label={label}>
            <div className="nav-group-label">{label}</div>
            {items.map(([id, text]) => (
              <button key={id} className={page === id ? 'nav on' : 'nav'} onClick={() => go(id)}>
                {text}
              </button>
            ))}
          </div>
        ))}
        <button className="nav" onClick={logout}>
          Logout
        </button>
      </nav>
      <main ref={mainRef}>
        {['home', 'interview', 'adaptive', 'aptitude', 'coding'].includes(page) ? <HintBox page={page} /> : null}
        {page === 'home' && <Home user={user} go={go} />}
        {page === 'resume' && (
          <Resume
            onStartInterview={startInterviewFor}
            onAnalyzed={(matched, missing, level) => setResumeCtx({ analyzed: true, matched, missing, level })}
          />
        )}
        {page === 'adaptive' && <Adaptive resumeCtx={resumeCtx} presetRole={presetRole} />}
        {page === 'interview' && <Interview resumeCtx={resumeCtx} presetRole={presetRole} />}
        {page === 'aptitude' && <Aptitude />}
        {page === 'coding' && <Coding />}
        {page === 'revision' && <Revision />}
        {page === 'timed' && <TimedTest />}
        {page === 'voice' && <Voice />}
        {page === 'builder' && <Builder user={user} />}
        {page === 'plan' && <Plan />}
        {page === 'classes' && <Classes staff={user.role === 'admin' || user.role === 'faculty'} />}
        {page === 'faculty' && (user.role === 'admin' || user.role === 'faculty') && <Faculty />}
        {page === 'simulation' && <Simulation resumeCtx={resumeCtx} />}
        {page === 'dashboard' && <Dashboard user={user} onLogout={logout} />}
        {page === 'account' && <Dashboard key="account" accountOnly user={user} onLogout={logout} />}
        {page === 'admin' && user.role === 'admin' && <Admin />}
      </main>
    </div>
  )
}
