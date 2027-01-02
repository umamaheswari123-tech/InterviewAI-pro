import { useState } from 'react'

export function Alert({ kind = 'error', children }) {
  if (!children) return null
  return (
    <div className={`alert ${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}

// A password box with an eye button to show or hide what is typed.
export function PasswordInput(props) {
  const [show, setShow] = useState(false)
  const label = show ? 'Hide typed text' : 'Reveal typed text'
  return (
    <span className="pw">
      <input {...props} type={show ? 'text' : 'password'} />
      <button type="button" className="pw-eye" aria-label={label} title={label} onClick={() => setShow(!show)}>
        <svg
          viewBox="0 0 24 24"
          width="20"
          height="20"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          aria-hidden="true"
        >
          <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
          <circle cx="12" cy="12" r="3" />
          {show ? <path d="M3 3l18 18" /> : null}
        </svg>
      </button>
    </span>
  )
}

export function Metric({ label, value, hint }) {
  return (
    <div className="metric">
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value}</div>
      {hint ? <div className="metric-hint">{hint}</div> : null}
    </div>
  )
}

export function Bar({ label, value }) {
  return (
    <div className="bar-row">
      <span className="bar-label">{label}</span>
      <div className="bar-track">
        <div className="bar-fill" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
      </div>
      <span className="bar-value">{value}%</span>
    </div>
  )
}

export function Resources({ items }) {
  // items: [{topic, resources:[{title,url}]}]
  if (!items || !items.length) return null
  return (
    <ul className="resources">
      {items.map((it) => (
        <li key={it.topic}>
          <strong>{it.topic}</strong> →{' '}
          {it.resources.map((r, i) => (
            <span key={r.url}>
              {i ? ' · ' : ''}
              <a href={r.url} target="_blank" rel="noreferrer">
                {r.title}
              </a>
            </span>
          ))}
        </li>
      ))}
    </ul>
  )
}

export function Expander({ title, children, open = false }) {
  const [isOpen, setOpen] = useState(open)
  return (
    <div className="expander">
      <button type="button" className="expander-head" aria-expanded={isOpen} onClick={() => setOpen(!isOpen)}>
        {isOpen ? '▾' : '▸'} {title}
      </button>
      {isOpen ? <div className="expander-body">{children}</div> : null}
    </div>
  )
}

// Simple dependency-free SVG line chart. series: {name: [numbers 0-100]}
const COLORS = ['#1f77b4', '#2ca02c', '#d62728', '#9467bd', '#ff7f0e']
export function LineChart({ series, title }) {
  const names = Object.keys(series)
  const n = Math.max(0, ...names.map((k) => series[k].length))
  if (!n) return null
  const W = 560,
    H = 220,
    L = 36,
    R = 12,
    T = 12,
    B = 28
  const x = (i) => L + (n === 1 ? (W - L - R) / 2 : (i * (W - L - R)) / (n - 1))
  const y = (v) => T + (1 - Math.max(0, Math.min(100, v)) / 100) * (H - T - B)
  return (
    <figure className="chart">
      {title ? <figcaption>{title}</figcaption> : null}
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title || 'chart'}>
        {[0, 25, 50, 75, 100].map((g) => (
          <g key={g}>
            <line x1={L} x2={W - R} y1={y(g)} y2={y(g)} stroke="#ddd" />
            <text x={L - 6} y={y(g) + 4} fontSize="10" textAnchor="end" fill="#666">
              {g}
            </text>
          </g>
        ))}
        {names.map((name, k) => (
          <g key={name}>
            <polyline
              fill="none"
              stroke={COLORS[k % COLORS.length]}
              strokeWidth="2"
              points={series[name].map((v, i) => `${x(i)},${y(v)}`).join(' ')}
            />
            {series[name].map((v, i) => (
              <circle key={i} cx={x(i)} cy={y(v)} r="3" fill={COLORS[k % COLORS.length]} />
            ))}
          </g>
        ))}
        {Array.from({ length: n }, (_, i) => (
          <text key={i} x={x(i)} y={H - 8} fontSize="10" textAnchor="middle" fill="#666">
            {i + 1}
          </text>
        ))}
      </svg>
      {names.length > 1 ? (
        <div className="legend">
          {names.map((name, k) => (
            <span key={name}>
              <i style={{ background: COLORS[k % COLORS.length] }} />
              {name}
            </span>
          ))}
        </div>
      ) : null}
    </figure>
  )
}

// Circular score (0-100) in the style of online resume checkers
export function ScoreRing({ value, label, size = 120 }) {
  const v = Math.max(0, Math.min(100, Number(value) || 0))
  const r = 48
  const circ = 2 * Math.PI * r
  const color = v >= 85 ? '#2e7d32' : v >= 70 ? '#7cb342' : v >= 50 ? '#f9a825' : '#d32f2f'
  return (
    <div
      className="ring"
      role="img"
      aria-label={`${label || 'Score'} ${v} out of 100`}
      style={{ width: size, height: size }}
    >
      <svg viewBox="0 0 120 120" width={size} height={size}>
        <circle cx="60" cy="60" r={r} fill="none" stroke="#e3e8ef" strokeWidth="10" />
        <circle
          cx="60"
          cy="60"
          r={r}
          fill="none"
          stroke={color}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={`${(circ * v) / 100} ${circ}`}
          transform="rotate(-90 60 60)"
        />
      </svg>
      <div className="ring-text">
        <strong>{v}</strong>
        <span>/100</span>
      </div>
    </div>
  )
}
