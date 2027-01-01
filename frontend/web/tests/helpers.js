import { vi } from 'vitest'

// Router-style fetch mock: routes = { 'GET /api/me': (body) => data | [status, data] }
export function mockFetch(routes) {
  const calls = []
  const fn = vi.fn(async (url, opts = {}) => {
    const method = (opts.method || 'GET').toUpperCase()
    const path = String(url).split('?')[0]
    const key = `${method} ${path}`
    calls.push({ key, url: String(url), opts })
    const handler = routes[key]
    if (!handler) return new Response(JSON.stringify({ detail: `no mock for ${key}` }), { status: 404 })
    let body
    try {
      body = opts.body && typeof opts.body === 'string' ? JSON.parse(opts.body) : opts.body
    } catch {
      body = opts.body
    }
    const out = await handler(body, opts)
    const [status, data] = Array.isArray(out) && typeof out[0] === 'number' ? out : [200, out]
    return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } })
  })
  fn.calls = calls
  globalThis.fetch = fn
  return fn
}

export const USER = { id: 2, username: 'bob', email: '', role: 'user' }
export const ADMIN = { id: 1, username: 'boss', email: '', role: 'admin' }
