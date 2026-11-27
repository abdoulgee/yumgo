/**
 * Where to send someone after they log in or register.
 *
 * Accepts `?next=` (used by invitation links) or router state set by a
 * protected route. Only same-site paths are honoured — an absolute URL here
 * would make the login page an open redirect that phishing could point at any
 * domain.
 */

const DEFAULT_DESTINATION = '/dashboard'

export function safeRedirect(target) {
  if (typeof target !== 'string' || !target) return DEFAULT_DESTINATION
  // Must be a root-relative path, and "//evil.com" is protocol-relative.
  if (!target.startsWith('/') || target.startsWith('//')) return DEFAULT_DESTINATION
  return target
}

export function redirectFrom(location, searchParams) {
  return safeRedirect(searchParams?.get('next') || location?.state?.from)
}
