/**
 * Where the short-lived access token lives.
 *
 * The durable session is the HttpOnly refresh cookie, which JavaScript cannot
 * read — that is the point. This holds only the access token, in memory, so
 * an XSS payload cannot lift a session out of storage and replay it later.
 * A reload silently re-acquires one from the refresh cookie.
 *
 * `sessionStorage` is used as a fallback so a tab reload does not flash the
 * signed-out UI while the refresh call is in flight. It holds at most 15
 * minutes of access, never the session itself.
 */

const KEY = 'yumgo.access'

let memoryToken = null

function safe(run, fallback = null) {
  try {
    return run()
  } catch {
    // Private browsing modes can throw on storage access.
    return fallback
  }
}

export function getToken() {
  return memoryToken ?? safe(() => window.sessionStorage.getItem(KEY), null)
}

export function setToken(token) {
  memoryToken = token
  safe(() => window.sessionStorage.setItem(KEY, token))
}

export function clearToken() {
  memoryToken = null
  safe(() => {
    window.sessionStorage.removeItem(KEY)
    // Remove the pre-refresh-token key so an upgraded client does not keep a
    // stale credential in localStorage forever.
    window.localStorage.removeItem('yumgo.token')
  })
}
