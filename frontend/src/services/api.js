const localApiHost = window.location.hostname === 'localhost' ? 'localhost' : '127.0.0.1'
const API_BASE = import.meta.env.VITE_API_URL || `http://${localApiHost}:5000`
let csrfToken = ''

async function getCsrfToken() {
  if (csrfToken) return csrfToken
  const response = await fetch(`${API_BASE}/api/csrf`, { credentials: 'include' })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(payload.error || 'Could not start a secure session.')
  csrfToken = payload.csrf_token || ''
  return csrfToken
}

async function request(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase()
  const needsCsrf = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)
    && (['/api/register', '/api/login', '/api/logout'].includes(path) || path.startsWith('/api/admin/'))
  const headers = { ...options.headers }
  if (needsCsrf) headers['X-CSRF-Token'] = await getCsrfToken()
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(payload.error || 'The EcoVision service is unavailable.')
  if (payload.csrf_token) csrfToken = payload.csrf_token
  return payload
}

export function mediaUrl(path) {
  if (!path) return null
  return path.startsWith('http') ? path : `${API_BASE}${path}`
}

export function health() { return request('/health') }
export function getCurrentUser() { return request('/api/me') }
export function registerAccount(account) {
  return request('/api/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(account),
  })
}
export function loginAccount(credentials) {
  return request('/api/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(credentials),
  })
}
export function logoutAccount() { return request('/api/logout', { method: 'POST' }) }
export function getAdminOverview() { return request('/api/admin/overview') }
export function getAdminUsers() { return request('/api/admin/users') }
export function updateAdminUser(id, changes) {
  return request(`/api/admin/users/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(changes),
  })
}
export function getHistory() { return request('/api/history') }
export function getAnalytics() { return request('/api/analytics') }
export function getInventory() { return request('/api/inventory') }
export function getPrediction(id) { return request(`/api/history/${id}`) }
export function deletePrediction(id) { return request(`/api/history/${id}`, { method: 'DELETE' }) }
export function getBatches() { return request('/api/batches') }
export function getBatchInsights() { return request('/api/insights/summary') }

export function createBatch(batch) {
  return request('/api/batches', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(batch),
  })
}

export function inspectBatch(id, files, views, qualityGrade, qualityNotes, qualityDetails) {
  const form = new FormData()
  files.forEach(file => form.append('images', file))
  form.append('views', JSON.stringify(views))
  if (qualityGrade) form.append('quality_grade', qualityGrade)
  form.append('quality_notes', qualityNotes)
  form.append('quality_details', JSON.stringify(qualityDetails))
  return request(`/api/batches/${id}/inspect`, { method: 'POST', body: form })
}

export function recordStorageReading(id, reading) {
  return request(`/api/batches/${id}/readings`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(reading),
  })
}

export function getStorageReadings(id) { return request(`/api/batches/${id}/readings`) }

export function recordWaste(id, event) {
  return request(`/api/batches/${id}/waste`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(event),
  })
}

export function batchQrUrl(id) { return `${API_BASE}/api/batches/${id}/qr` }
export function reportUrl(type) { return `${API_BASE}/api/reports.csv?type=${encodeURIComponent(type)}` }
export function pdfReportUrl(type) { return `${API_BASE}/api/reports.pdf?type=${encodeURIComponent(type)}` }
export function pdfPredictionUrl(id, confirmedFruit = '', confirmedCondition = '') {
  const query = new URLSearchParams({ confirmed_fruit: confirmedFruit, confirmed_condition: confirmedCondition })
  return `${API_BASE}/api/history/${encodeURIComponent(id)}/report.pdf?${query}`
}

export async function predictFruit(file) {
  const form = new FormData()
  form.append('file', file)
  return request('/predict', { method: 'POST', body: form })
}

export default {
  getCurrentUser, registerAccount, loginAccount, logoutAccount,
  getAdminOverview, getAdminUsers, updateAdminUser,
  health, getHistory, getAnalytics, getInventory, getPrediction, deletePrediction,
  getBatches, getBatchInsights, createBatch, inspectBatch, recordStorageReading,
  getStorageReadings, recordWaste, batchQrUrl, reportUrl, pdfReportUrl, pdfPredictionUrl, predictFruit, mediaUrl,
}
