import { useEffect, useRef, useState } from 'react'

export function fmt(sec) {
  const s = Math.max(0, Math.round(sec))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

// Counts down from `seconds`; calls onEnd once when it reaches zero. Restart it by changing `resetKey`.
export function useCountdown(seconds, onEnd, resetKey = 0, running = true) {
  const [left, setLeft] = useState(seconds)
  const endRef = useRef(onEnd)
  const firedRef = useRef(false)
  endRef.current = onEnd
  useEffect(() => {
    setLeft(seconds)
    firedRef.current = false
  }, [seconds, resetKey])
  useEffect(() => {
    if (!running) return undefined
    const t = setInterval(
      () =>
        setLeft((v) => {
          if (v <= 1) {
            if (!firedRef.current) {
              firedRef.current = true
              setTimeout(() => endRef.current && endRef.current(), 0)
            }
            return 0
          }
          return v - 1
        }),
      1000,
    )
    return () => clearInterval(t)
  }, [running, resetKey, seconds])
  return left
}

export function Timer({ left, total }) {
  const low = left <= 60
  return (
    <div className={low ? 'timer low' : 'timer'} role="timer" aria-label={`Time left ${fmt(left)}`} data-testid="timer">
      ⏱ {fmt(left)} <span className="muted small">of {fmt(total)}</span>
    </div>
  )
}
