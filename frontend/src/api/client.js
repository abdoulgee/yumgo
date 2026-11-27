/**
 * Thin fetch wrapper around the Yumgo API.
 *
 * Two things happen here beyond calling fetch:
 *
 *  - Errors are normalised. Every backend failure is `{ detail, request_id }`,
 *    which becomes an `ApiError` carrying a message safe to show the user.
 *  - Expired access tokens are refreshed transparently. Access tokens are
 *    short-lived by design, so a 401 mid-session is normal, not exceptional:
 *    one refresh is attempted and the original request replayed once.
 */

import { clearToken, getToken, setToken } from './tokenStore'

// Empty in development so requests go through the Vite proxy on the same origin.
const BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

const CSRF_COOKIE = 'yumgo_csrf'
const CSRF_HEADER = 'X-CSRF-Token'

export class ApiError extends Error {
  constructor(message, status, requestId) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.requestId = requestId
  }
}

function readCookie(name) {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`))
  return match ? decodeURIComponent(match[1]) : null
}

/** Called when refreshing fails, so the app can drop to a signed-out state. */
let onSessionExpired = () => {}
export function setSessionExpiredHandler(handler) {
  onSessionExpired = handler
}

// A single in-flight refresh shared by every request that gets a 401, so a
// page issuing five parallel calls does not rotate the token five times —
// which, with single-use rotation, would revoke the whole session.
let refreshInFlight = null

async function refreshSession() {
  const csrf = readCookie(CSRF_COOKIE)
  const response = await fetch(`${BASE_URL}/api/auth/refresh`, {
    method: 'POST',
    credentials: 'include',
    headers: csrf ? { [CSRF_HEADER]: csrf } : {},
  })
  if (!response.ok) throw new ApiError('Session expired', response.status)

  const data = await response.json()
  setToken(data.access_token)
  return data
}

function ensureRefresh() {
  if (!refreshInFlight) {
    refreshInFlight = refreshSession().finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

async function rawRequest(path, { method, body, formData, auth, signal }) {
  const headers = {}
  // The browser sets its own multipart boundary — never override it.
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  if (auth) {
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
  }

  const csrf = readCookie(CSRF_COOKIE)
  if (csrf) headers[CSRF_HEADER] = csrf

  let payload
  if (formData !== undefined) payload = formData
  else if (body !== undefined) payload = JSON.stringify(body)

  return fetch(`${BASE_URL}${path}`, {
    method,
    headers,
    body: payload,
    signal,
    // Needed for the HttpOnly refresh cookie to travel with the request.
    credentials: 'include',
  })
}

async function request(
  path,
  { method = 'GET', body, formData, auth = false, signal, _retried = false } = {}
) {
  let response
  try {
    response = await rawRequest(path, { method, body, formData, auth, signal })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError('Could not reach the server. Check your connection and try again.', 0)
  }

  // An expired access token is expected, not exceptional. Refresh once and
  // replay; a second failure means the session is genuinely over.
  const isRefreshCall = path.startsWith('/api/auth/refresh')
  if (response.status === 401 && auth && !_retried && !isRefreshCall) {
    try {
      await ensureRefresh()
      return request(path, { method, body, formData, auth, signal, _retried: true })
    } catch {
      clearToken()
      onSessionExpired()
      throw new ApiError('Your session has expired. Please log in again.', 401)
    }
  }

  if (response.status === 204) return null

  let data = null
  try {
    data = await response.json()
  } catch {
    data = null
  }

  if (!response.ok) {
    const detail = data?.detail
    const message =
      typeof detail === 'string' ? detail : 'Something went wrong. Please try again.'
    throw new ApiError(message, response.status, data?.request_id)
  }

  return data
}

/** Build a query string, dropping empty values so URLs stay readable. */
function queryString(params = {}) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '' || value === false) continue
    search.set(key, value)
  }
  const encoded = search.toString()
  return encoded ? `?${encoded}` : ''
}

/** Absolute URL for an API path — used for <img src> on attachments. */
export function apiUrl(path) {
  return `${BASE_URL}${path}`
}

export { BASE_URL, refreshSession }

export const api = {
  // --- Auth ---

  register: (data) => request('/api/auth/register', { method: 'POST', body: data }),

  login: (data) => request('/api/auth/login', { method: 'POST', body: data }),

  logout: () => request('/api/auth/logout', { method: 'POST' }),

  me: () => request('/api/auth/me', { auth: true }),

  checkAvailability: (field, value, signal) =>
    request(`/api/auth/availability${queryString({ field, value })}`, { signal }),

  stats: () => request('/api/auth/stats'),

  // --- Escrows ---

  createEscrow: (data) => request('/api/escrows', { method: 'POST', body: data, auth: true }),

  listEscrows: (params, signal) =>
    request(`/api/escrows${queryString(params)}`, { auth: true, signal }),

  getEscrow: (id, signal) => request(`/api/escrows/${id}`, { auth: true, signal }),

  escrowAction: (id, action, payload = {}) =>
    request(`/api/escrows/${id}/actions/${action}`, {
      method: 'POST',
      body: { note: '', tx_hash: '', ...payload },
      auth: true,
    }),

  reissueInvite: (id) => request(`/api/escrows/${id}/invite`, { method: 'POST', auth: true }),

  // --- Invitations ---

  previewInvite: (token, signal) => request(`/api/invites/${token}`, { auth: true, signal }),

  acceptInvite: (token) => request(`/api/invites/${token}/accept`, { method: 'POST', auth: true }),

  rejectInvite: (token) => request(`/api/invites/${token}/reject`, { method: 'POST', auth: true }),

  // --- Chat ---

  getMessages: (id, params, signal) =>
    request(`/api/escrows/${id}/messages${queryString(params)}`, { auth: true, signal }),

  uploadImage: (id, file, caption = '') => {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('caption', caption)
    return request(`/api/escrows/${id}/messages/image`, {
      method: 'POST',
      formData,
      auth: true,
    })
  },

  markRead: (id) => request(`/api/escrows/${id}/read`, { method: 'POST', auth: true }),

  getReceipts: (id, signal) => request(`/api/escrows/${id}/receipts`, { auth: true, signal }),

  chatTicket: (id) => request(`/api/escrows/${id}/chat/ticket`, { method: 'POST', auth: true }),

  // --- Notifications ---

  notifications: (params, signal) =>
    request(`/api/notifications${queryString(params)}`, { auth: true, signal }),

  markNotificationsRead: () =>
    request('/api/notifications/read', { method: 'POST', auth: true }),

  // --- Admin ---

  admin: {
    stats: (signal) => request('/api/admin/stats', { auth: true, signal }),

    users: (params, signal) =>
      request(`/api/admin/users${queryString(params)}`, { auth: true, signal }),

    suspendUser: (id, reason) =>
      request(`/api/admin/users/${id}/suspend`, {
        method: 'POST',
        body: { reason },
        auth: true,
      }),

    reinstateUser: (id) =>
      request(`/api/admin/users/${id}/reinstate`, { method: 'POST', auth: true }),

    setStaff: (id, grant) =>
      request(`/api/admin/users/${id}/staff${queryString({ grant })}`, {
        method: 'POST',
        auth: true,
      }),

    escrows: (params, signal) =>
      request(`/api/admin/escrows${queryString(params)}`, { auth: true, signal }),

    escrow: (id, signal) => request(`/api/admin/escrows/${id}`, { auth: true, signal }),

    cancelEscrow: (id, reason) =>
      request(`/api/admin/escrows/${id}/cancel`, {
        method: 'POST',
        body: { reason },
        auth: true,
      }),

    transactions: (params, signal) =>
      request(`/api/admin/transactions${queryString(params)}`, { auth: true, signal }),

    confirmTransaction: (id, payload) =>
      request(`/api/admin/transactions/${id}/confirm`, {
        method: 'POST',
        body: { note: '', tx_hash: '', address: '', ...payload },
        auth: true,
      }),

    rejectTransaction: (id, reason) =>
      request(`/api/admin/transactions/${id}/reject`, {
        method: 'POST',
        body: { reason },
        auth: true,
      }),

    wallets: (signal) => request('/api/admin/wallets', { auth: true, signal }),

    updateWallet: (currency, payload) =>
      request(`/api/admin/wallets/${currency}`, { method: 'PUT', body: payload, auth: true }),

    messages: (params, signal) =>
      request(`/api/admin/messages${queryString(params)}`, { auth: true, signal }),

    hideMessage: (id, reason) =>
      request(`/api/admin/messages/${id}/hide`, {
        method: 'POST',
        body: { reason },
        auth: true,
      }),

    restoreMessage: (id) =>
      request(`/api/admin/messages/${id}/restore`, { method: 'POST', auth: true }),

    audit: (params, signal) =>
      request(`/api/admin/audit${queryString(params)}`, { auth: true, signal }),
  },
}
