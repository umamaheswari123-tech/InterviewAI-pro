// Talks to py-worker.js and returns the same shape as POST /api/coding/submit.
export const LIMITS = { load: 90000, run: 5000 }
let worker = null

function stop() {
  if (worker) worker.terminate()
  worker = null
}

export function runInBrowser(problem, code) {
  const total = problem.total
  const fail = (error) => ({ ok: false, error, passed: 0, total, percent: 0, cases: [] })
  if (code.length > 5000) return Promise.resolve(fail('Code is too long (max 5000 characters).'))
  return new Promise((resolve) => {
    let timer
    const finish = (result, kill) => {
      clearTimeout(timer)
      if (kill) stop()
      resolve(result)
    }
    try {
      worker = worker || new Worker('/py-worker.js')
    } catch {
      return resolve(fail('This browser cannot run Python. Use a recent Chrome, Edge or Firefox.'))
    }
    timer = setTimeout(
      () => finish(fail('Python could not be loaded. Check your internet connection and try again.'), true),
      LIMITS.load,
    )
    worker.onerror = () =>
      finish(fail('Python could not be loaded. Check your internet connection and try again.'), true)
    worker.onmessage = ({ data }) => {
      if (data.type === 'started') {
        clearTimeout(timer)
        timer = setTimeout(
          () => finish(fail('Time limit exceeded (5s). Check for an infinite loop or very slow logic.'), true),
          LIMITS.run,
        )
      } else if (data.type === 'error') {
        finish(fail('Error: ' + data.error), !data.error.includes('Error'))
      } else {
        try {
          const cases = JSON.parse(data.out.split('@@RESULTS@@').pop().split('\n')[0])
          const passed = cases.filter((c) => c.ok).length
          finish({ ok: true, error: null, passed, total, percent: Math.round((1000 * passed) / total) / 10, cases })
        } catch {
          finish(fail('Your code did not finish running.'))
        }
      }
    }
    worker.postMessage({ script: `${code}\n${problem.harness}` })
  })
}
