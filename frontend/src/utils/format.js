/** Display formatting shared across the escrow and chat views. */

/**
 * The API sends amounts as fixed-point strings ("0.07500000") to preserve
 * precision. Trailing zeros are trimmed for display, but the string is never
 * converted to a Number — that would reintroduce the rounding it avoids.
 */
export function formatAmount(amount) {
  if (amount === null || amount === undefined) return '—'
  const text = String(amount)
  if (!text.includes('.')) return text
  const trimmed = text.replace(/0+$/, '').replace(/\.$/, '')
  return trimmed || '0'
}

export function formatMoney(amount, currencyLabel) {
  return `${formatAmount(amount)} ${currencyLabel ?? ''}`.trim()
}

/** The API returns UTC; SQLite drops the offset, so add it back before parsing. */
export function parseDate(value) {
  if (!value) return null
  const iso = value.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatDateTime(value) {
  const date = parseDate(value)
  if (!date) return '—'
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export function formatDate(value) {
  const date = parseDate(value)
  if (!date) return '—'
  return date.toLocaleDateString(undefined, { dateStyle: 'medium' })
}

export function formatTime(value) {
  const date = parseDate(value)
  if (!date) return ''
  return date.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
}

/** "3 days left", "Expired" — the countdown shown on escrow rows. */
export function timeRemaining(value) {
  const date = parseDate(value)
  if (!date) return '—'

  const milliseconds = date.getTime() - Date.now()
  if (milliseconds <= 0) return 'Expired'

  const minutes = Math.floor(milliseconds / 60000)
  const hours = Math.floor(minutes / 60)
  const days = Math.floor(hours / 24)

  if (days >= 1) return `${days} day${days === 1 ? '' : 's'} left`
  if (hours >= 1) return `${hours} hour${hours === 1 ? '' : 's'} left`
  return `${Math.max(minutes, 1)} min left`
}

/** Compact relative time for chat separators and receipts. */
export function timeAgo(value) {
  const date = parseDate(value)
  if (!date) return ''

  const seconds = Math.floor((Date.now() - date.getTime()) / 1000)
  if (seconds < 45) return 'just now'
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days}d ago`
  return formatDate(value)
}

/** Whether two messages fall on different calendar days. */
export function isNewDay(previous, current) {
  const before = parseDate(previous)
  const after = parseDate(current)
  if (!before || !after) return Boolean(after)
  return before.toDateString() !== after.toDateString()
}

export function formatDayHeading(value) {
  const date = parseDate(value)
  if (!date) return ''

  const today = new Date()
  const yesterday = new Date()
  yesterday.setDate(today.getDate() - 1)

  if (date.toDateString() === today.toDateString()) return 'Today'
  if (date.toDateString() === yesterday.toDateString()) return 'Yesterday'
  return date.toLocaleDateString(undefined, { dateStyle: 'full' })
}

export function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}
