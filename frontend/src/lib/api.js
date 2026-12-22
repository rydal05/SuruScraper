// Thin JSON client for the Flask /api routes. Errors carry the server's `error` text.
export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

async function request(method, path, body) {
  const response = await fetch(`/api${path}`, {
    method,
    credentials: 'same-origin',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })

  let data = {}
  try {
    data = await response.json()
  } catch {
    // non-JSON (e.g. proxy error page)
  }

  if (!response.ok) {
    throw new ApiError(data.error || `Request failed (${response.status})`, response.status)
  }
  return data
}

export const api = {
  session: () => request('GET', '/auth/session'),
  register: (username, password) => request('POST', '/auth/register', { username, password }),
  login: (username, password) => request('POST', '/auth/login', { username, password }),
  forgotPassword: (username) => request('POST', '/auth/forgot-password', { username }),
  logout: () => request('POST', '/auth/logout'),

  items: () => request('GET', '/items'),
  addItem: (url) => request('POST', '/items', { url }), // site (.com / .jp) is inferred server-side
  deleteItem: (id) => request('DELETE', `/items/${id}`),
  scrapeNow: () => request('POST', '/scrape'),

  settings: () => request('GET', '/settings'),
  saveSettings: (settings) => request('PUT', '/settings', settings),
  importSeed: () => request('POST', '/settings/import-seed'),
}
