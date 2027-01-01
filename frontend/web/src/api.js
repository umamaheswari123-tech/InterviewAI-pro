// Thin client for the FastAPI backend. Token is kept in localStorage.
const BASE = (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_URL) || ''
let token = typeof localStorage !== 'undefined' ? localStorage.getItem('iai_token') : null

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

export function setToken(t) {
  token = t
  if (t) localStorage.setItem('iai_token', t)
  else localStorage.removeItem('iai_token')
}
export const getToken = () => token

function messageFrom(detail) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join('; ')
  return 'Something went wrong.'
}

async function request(path, { method = 'GET', json, form, raw = false } = {}) {
  const headers = {}
  if (token) headers.Authorization = `Bearer ${token}`
  let body
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (form) body = form
  const res = await fetch(BASE + path, { method, headers, body })
  if (res.status === 401 && token && !path.startsWith('/api/auth')) {
    setToken(null)
    window.dispatchEvent(new Event('iai-logout'))
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      detail = messageFrom((await res.json()).detail)
    } catch {
      /* not JSON */
    }
    throw new ApiError(detail, res.status)
  }
  return raw ? res : res.json()
}

export async function downloadPdf(path, filename, json) {
  const res = await request(path, { raw: true, method: json ? 'POST' : 'GET', json })
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const api = {
  register: (b) => request('/api/auth/register', { method: 'POST', json: b }),
  login: (b) => request('/api/auth/login', { method: 'POST', json: b }),
  me: () => request('/api/me'),
  emailResetStatus: () => request('/api/auth/email-reset'),
  emailResetRequest: (b) => request('/api/auth/email-reset/request', { method: 'POST', json: b }),
  emailResetConfirm: (b) => request('/api/auth/email-reset/confirm', { method: 'POST', json: b }),
  changeEmail: (b) => request('/api/me/email', { method: 'PUT', json: b }),
  changePassword: (b) => request('/api/me/password', { method: 'POST', json: b }),
  deleteHistory: () => request('/api/me/history', { method: 'DELETE' }),
  deleteAccount: () => request('/api/me', { method: 'DELETE' }),
  capabilities: () => request('/api/capabilities'),
  categories: () => request('/api/categories'),
  roles: () => request('/api/roles'),
  // job description, role and domain are all optional
  analyzeResume: (file, { jd = '', role = '', domain = '' } = {}) => {
    const form = new FormData()
    form.append('file', file)
    form.append('jd_text', jd)
    form.append('role', role)
    form.append('domain', domain)
    return request('/api/resume/analyze', { method: 'POST', form })
  },
  resetPassword: (b) => request('/api/auth/reset', { method: 'POST', json: b }),
  newRecoveryCode: (password) => request('/api/me/recovery-code', { method: 'POST', json: { password } }),
  resumeHistory: () => request('/api/resume/history'),
  facultyBatch: () => request('/api/faculty/batch'),
  readiness: () => request('/api/readiness'),
  revision: () => request('/api/revision'),
  revisionAnswer: (b) => request('/api/revision/answer', { method: 'POST', json: b }),
  simulationSave: (b) => request('/api/simulation/save', { method: 'POST', json: b }),
  simulationHistory: () => request('/api/simulation/history'),
  aiCoach: (b) => request('/api/ai/coach', { method: 'POST', json: b }),
  companyTypes: () => request('/api/company-types'),
  adaptiveStep: (b) => request('/api/adaptive/step', { method: 'POST', json: b }),
  preferences: () => request('/api/preferences'),
  savePreferences: (b) => request('/api/preferences', { method: 'PUT', json: b }),
  startInterview: (b) => request('/api/interview/start', { method: 'POST', json: b }),
  submitInterview: (b) => request('/api/interview/submit', { method: 'POST', json: b }),
  proctorFrame: (blob) => {
    const form = new FormData()
    form.append('file', blob, 'frame.jpg')
    return request('/api/proctor/frame', { method: 'POST', form })
  },
  proctorCheck: (blob) => {
    const form = new FormData()
    form.append('file', blob, 'snapshot.jpg')
    return request('/api/proctor/check', { method: 'POST', form })
  },
  transcribe: (blob) => {
    const form = new FormData()
    form.append('file', blob, 'answer.wav')
    return request('/api/voice/transcribe', { method: 'POST', form })
  },
  aptitudeQuestions: (category, n) => request(`/api/aptitude/questions?category=${category}&n=${n}`),
  submitAptitude: (b) => request('/api/aptitude/submit', { method: 'POST', json: b }),
  codingProblems: () => request('/api/coding/problems'),
  saveCodeResult: (b) => request('/api/coding/result', { method: 'POST', json: b }),
  submitCode: (b) => request('/api/coding/submit', { method: 'POST', json: b }),
  dashboard: () => request('/api/dashboard'),
  classes: () => request('/api/classes'),
  createClass: (name) => request('/api/classes', { method: 'POST', json: { name } }),
  joinClass: (code) => request('/api/classes/join', { method: 'POST', json: { code } }),
  deleteClass: (id) => request(`/api/classes/${id}`, { method: 'DELETE' }),
  addAssignment: (id, b) => request(`/api/classes/${id}/assignments`, { method: 'POST', json: b }),
  classProgress: (id) => request(`/api/classes/${id}/progress`),
  consent: () => request('/api/review/consent'),
  setConsent: (allow) => request('/api/review/consent', { method: 'PUT', json: { allow } }),
  reviewNext: () => request('/api/review/next'),
  reviewRate: (b) => request('/api/review/rate', { method: 'POST', json: b }),
  reviewReport: () => request('/api/review/report'),
  studyPlan: () => request('/api/study-plan'),
  followUp: (b) => request('/api/voice/follow-up', { method: 'POST', json: b }),
  proposeQuestion: (b) => request('/api/faculty/questions', { method: 'POST', json: b }),
  admin: {
    stats: () => request('/api/admin/stats'),
    users: (page = 1) => request(`/api/admin/users?page=${page}`),
    audit: (page = 1) => request(`/api/admin/audit?page=${page}`),
    setRole: (id, role) => request(`/api/admin/users/${id}/role`, { method: 'PUT', json: { role } }),
    resetPassword: (id) => request(`/api/admin/users/${id}/password`, { method: 'PUT' }),
    importQuestions: (file) => {
      const form = new FormData()
      form.append('file', file)
      return request('/api/admin/questions/import', { method: 'POST', form })
    },
    analytics: () => request('/api/admin/analytics'),
    deleteUser: (id) => request(`/api/admin/users/${id}`, { method: 'DELETE' }),
    questions: (page = 1) => request(`/api/admin/questions?page=${page}`),
    addQuestion: (q) => request('/api/admin/questions', { method: 'POST', json: q }),
    updateQuestion: (id, q) => request(`/api/admin/questions/${id}`, { method: 'PUT', json: q }),
    setActive: (id, active) => request(`/api/admin/questions/${id}/active?active=${active}`, { method: 'PUT' }),
    deleteQuestion: (id) => request(`/api/admin/questions/${id}`, { method: 'DELETE' }),
    addCategory: (c) => request('/api/admin/categories', { method: 'POST', json: c }),
    deleteCategory: (id) => request(`/api/admin/categories/${id}`, { method: 'DELETE' }),
  },
}
