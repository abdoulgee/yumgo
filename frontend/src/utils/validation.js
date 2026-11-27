/**
 * Client-side mirror of the backend's rules (app/schemas/user.py).
 *
 * This exists to give instant feedback, not to enforce anything — the server
 * revalidates every field.
 */

const USERNAME_PATTERN = /^[A-Za-z0-9_]+$/
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

export function validateUsername(value) {
  const username = value.trim()
  if (!username) return 'Choose a username.'
  if (username.length < 3) return 'Username must be at least 3 characters.'
  if (username.length > 32) return 'Username must be 32 characters or fewer.'
  if (!USERNAME_PATTERN.test(username)) {
    return 'Use letters, numbers and underscores only.'
  }
  return ''
}

export function validateEmail(value) {
  const email = value.trim()
  if (!email) return 'Enter your email address.'
  if (!EMAIL_PATTERN.test(email)) return 'Enter a valid email address.'
  return ''
}

export function validatePassword(value) {
  if (!value) return 'Choose a password.'
  if (value.length < 8) return 'Password must be at least 8 characters.'
  // bcrypt ignores anything past 72 bytes, so the server rejects longer ones.
  if (new TextEncoder().encode(value).length > 72) {
    return 'Password is too long (72 bytes maximum).'
  }
  if (!/[A-Za-z]/.test(value)) return 'Password must contain at least one letter.'
  if (!/\d/.test(value)) return 'Password must contain at least one number.'
  return ''
}

export function validateConfirmPassword(password, confirmation) {
  if (!confirmation) return 'Re-enter your password.'
  if (password !== confirmation) return 'Passwords do not match.'
  return ''
}
