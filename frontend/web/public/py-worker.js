/* Runs a student's Python inside this browser (Pyodide). Nothing is executed on the server. */
const BASE = 'https://cdn.jsdelivr.net/pyodide/v0.29.4/full/'
let ready

self.onmessage = async (e) => {
  try {
    if (!ready) {
      importScripts(BASE + 'pyodide.js')
      ready = self.loadPyodide({ indexURL: BASE })
    }
    const py = await ready
    let out = ''
    py.setStdout({
      batched: (s) => {
        if (out.length < 200000) out += s + '\n'
      },
    })
    self.postMessage({ type: 'started' })
    const scope = py.toPy({ __name__: '__main__' })
    try {
      py.runPython(e.data.script, { globals: scope })
    } finally {
      scope.destroy()
    }
    self.postMessage({ type: 'done', out })
  } catch (err) {
    const lines = String((err && err.message) || err)
      .trim()
      .split('\n')
    self.postMessage({ type: 'error', error: lines[lines.length - 1] })
  }
}
