import { describe, expect, it } from 'vitest'

import {
  validateConfirmPassword,
  validateEmail,
  validatePassword,
  validateUsername,
} from '../utils/validation'
import { safeRedirect } from '../utils/redirect'

describe('validateUsername', () => {
  it('accepts the allowed shape', () => {
    expect(validateUsername('trader_joe')).toBe('')
    expect(validateUsername('Alice01')).toBe('')
  })

  it('rejects anything the server would reject', () => {
    expect(validateUsername('ab')).toMatch(/3 characters/)
    expect(validateUsername('a'.repeat(33))).toMatch(/32 characters/)
    expect(validateUsername('has space')).toMatch(/letters, numbers/)
    expect(validateUsername('sym!bol')).toMatch(/letters, numbers/)
    expect(validateUsername('')).toMatch(/Choose a username/)
  })
})

describe('validateEmail', () => {
  it('accepts a plausible address', () => {
    expect(validateEmail('bea@example.com')).toBe('')
  })

  it('rejects malformed input', () => {
    for (const bad of ['not-an-email', 'a@b', '@example.com', 'a b@example.com']) {
      expect(validateEmail(bad)).not.toBe('')
    }
  })
})

describe('validatePassword', () => {
  it('requires length, a letter and a number', () => {
    expect(validatePassword('hunter2pass')).toBe('')
    expect(validatePassword('short1')).toMatch(/8 characters/)
    expect(validatePassword('abcdefghij')).toMatch(/number/)
    expect(validatePassword('1234567890')).toMatch(/letter/)
  })

  it('rejects passwords past bcrypt 72-byte limit', () => {
    // Would be silently truncated by bcrypt rather than rejected.
    expect(validatePassword('a1'.repeat(40))).toMatch(/too long/)
  })

  it('counts bytes, not characters', () => {
    // Each emoji is 4 bytes: 20 of them exceed 72 despite being 20 "characters".
    expect(validatePassword('a1' + '😀'.repeat(20))).toMatch(/too long/)
  })
})

describe('validateConfirmPassword', () => {
  it('requires a match', () => {
    expect(validateConfirmPassword('hunter2pass', 'hunter2pass')).toBe('')
    expect(validateConfirmPassword('hunter2pass', 'hunter2pas')).toMatch(/do not match/)
    expect(validateConfirmPassword('hunter2pass', '')).toMatch(/Re-enter/)
  })
})

describe('safeRedirect', () => {
  it('allows same-site paths', () => {
    expect(safeRedirect('/invite/abc')).toBe('/invite/abc')
    expect(safeRedirect('/dashboard?tab=pending')).toBe('/dashboard?tab=pending')
  })

  it('refuses to become an open redirect', () => {
    // A login page that forwards anywhere is a phishing primitive.
    expect(safeRedirect('https://evil.example.com')).toBe('/dashboard')
    expect(safeRedirect('//evil.example.com')).toBe('/dashboard')
    expect(safeRedirect('javascript:alert(1)')).toBe('/dashboard')
    expect(safeRedirect('')).toBe('/dashboard')
    expect(safeRedirect(null)).toBe('/dashboard')
  })
})
