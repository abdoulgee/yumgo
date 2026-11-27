/**
 * Deterministic avatar colour + initial for a name, so the same person always
 * gets the same colour across the header and their message bubbles — the small
 * visual anchor that makes a group chat readable.
 */

const PALETTE = [
  '#14507f',
  '#0f8a4d',
  '#9a6b00',
  '#6d3f9c',
  '#b0344f',
  '#0d6b6b',
  '#b5561f',
  '#3f5bb0',
]

export function avatarColor(name) {
  if (!name) return '#64748b'
  let hash = 0
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  return PALETTE[hash % PALETTE.length]
}

export function initial(name) {
  const trimmed = (name || '').trim()
  return trimmed ? trimmed.charAt(0).toUpperCase() : '·'
}
