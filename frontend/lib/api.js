// Cliente da API do painel web. Todas as chamadas usam `credentials: 'include'`
// para carregar o cookie de sessão (login único compartilhado).
//
// Sempre usa caminhos RELATIVOS (/api/*) — o proxy reverso (Next.js em dev,
// reverse proxy do EasyPanel em produção) encaminha para o FastAPI.
// Isso garante que os cookies de sessão são enviados corretamente (same-origin).
const API_BASE = ''

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const data = await res.json()
      detail = data.detail || detail
    } catch {
      // corpo não era JSON, mantém statusText
    }
    const err = new Error(detail)
    err.status = res.status
    throw err
  }
  if (res.status === 204) return null
  return res.json()
}

export const api = {
  login: (username, password) =>
    request('/api/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  logout: () => request('/api/logout', { method: 'POST' }),
  me: () => request('/api/me'),

  getConsultores: () => request('/api/consultores'),
  validateCotas: (cotas_text) =>
    request('/api/cotas/validate', { method: 'POST', body: JSON.stringify({ cotas_text }) }),

  createProcesso: (consultor, cotas_text) =>
    request('/api/processos', { method: 'POST', body: JSON.stringify({ consultor, cotas_text }) }),
  listProcessos: () => request('/api/processos'),
  getProcesso: (id) => request(`/api/processos/${id}`),
  stopProcesso: (id) => request(`/api/processos/${id}/stop`, { method: 'POST' }),
  verifyConsultor: (consultor) =>
    request(`/api/consultores/${encodeURIComponent(consultor)}/verify`, { method: 'POST' }),

  listFiles: (consultor) => request(`/api/consultores/${encodeURIComponent(consultor)}/files`),
  listMonths: (consultor) => request(`/api/consultores/${encodeURIComponent(consultor)}/months`),
  downloadFileUrl: (consultor, filename) =>
    `${API_BASE}/api/consultores/${encodeURIComponent(consultor)}/files/${encodeURIComponent(filename)}/download`,
  downloadZipUrl: (consultor, month) => {
    const qs = month ? `?month=${encodeURIComponent(month)}` : ''
    return `${API_BASE}/api/consultores/${encodeURIComponent(consultor)}/files/zip${qs}`
  },

  getPublicConfig: () => request('/api/config'),

  listLogFiles: () => request('/api/logs'),
  getLog: (filename) => request(`/api/logs/${encodeURIComponent(filename)}`),
  putLog: (filename, content) =>
    request(`/api/logs/${encodeURIComponent(filename)}`, { method: 'PUT', body: JSON.stringify({ content }) }),

  listUsers: () => request('/api/users'),
  createUser: (username, password, role = 'consultor') =>
    request('/api/users', { method: 'POST', body: JSON.stringify({ username, password, role }) }),
  setUserActive: (userId, active) =>
    request(`/api/users/${userId}/active`, { method: 'PATCH', body: JSON.stringify({ active }) }),
  setUserPassword: (userId, password) =>
    request(`/api/users/${userId}/password`, { method: 'PATCH', body: JSON.stringify({ password }) }),
}

function processoWsUrl(processoId, suffix) {
  if (API_BASE) {
    const wsBase = API_BASE.replace(/^http/, 'ws')
    return `${wsBase}/ws/processos/${processoId}/${suffix}`
  }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}/ws/processos/${processoId}/${suffix}`
}

export function processoLogsWsUrl(processoId) {
  return processoWsUrl(processoId, 'logs')
}

export function processoScreenWsUrl(processoId) {
  return processoWsUrl(processoId, 'screen')
}
