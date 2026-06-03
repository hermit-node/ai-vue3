const API_BASE = import.meta.env.VITE_API_BASE_URL || ''

function buildUrl(path) {
  if (path.startsWith('http://') || path.startsWith('https://')) return path
  return `${API_BASE}${path}`
}

function authHeaders(extra = {}) {
  const token = localStorage.getItem('app_api_token') || ''
  return token ? { ...extra, 'X-API-Token': token } : extra
}

async function parseResponse(response) {
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(data.error || `${response.status} ${response.statusText}`)
  }
  return data
}

export async function apiGet(path) {
  const response = await fetch(buildUrl(path), {
    headers: authHeaders(),
  })
  return parseResponse(response)
}

export async function apiPostJson(path, payload) {
  const response = await fetch(buildUrl(path), {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  return parseResponse(response)
}

export async function apiUpload(path, file) {
  const form = new FormData()
  form.append('file', file)

  const response = await fetch(buildUrl(path), {
    method: 'POST',
    headers: authHeaders(),
    body: form,
  })
  return parseResponse(response)
}

export async function apiDelete(path) {
  const response = await fetch(buildUrl(path), {
    method: 'DELETE',
    headers: authHeaders(),
  })
  return parseResponse(response)
}


export async function apiBlob(path) {
  const response = await fetch(buildUrl(path), {
    headers: authHeaders(),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(data.error || `${response.status} ${response.statusText}`)
  }
  return response.blob()
}
