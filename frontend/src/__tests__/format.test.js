import { describe, expect, it } from 'vitest'

import {
  formatAmount,
  formatBytes,
  formatMoney,
  isNewDay,
  parseDate,
  timeRemaining,
} from '../utils/format'

describe('formatAmount', () => {
  it('trims trailing zeros without touching the value', () => {
    expect(formatAmount('0.07500000')).toBe('0.075')
    expect(formatAmount('1.00000000')).toBe('1')
    expect(formatAmount('850')).toBe('850')
  })

  it('keeps the smallest unit visible', () => {
    expect(formatAmount('0.00000001')).toBe('0.00000001')
  })

  it('never routes through Number, which would lose precision', () => {
    // 0.1 + 0.2 in float is 0.30000000000000004; the string must survive intact.
    expect(formatAmount('0.30000000')).toBe('0.3')
    // 20 significant digits — a float would round this.
    expect(formatAmount('12345678.90123456')).toBe('12345678.90123456')
  })

  it('handles missing values', () => {
    expect(formatAmount(null)).toBe('—')
    expect(formatAmount(undefined)).toBe('—')
  })

  it('does not turn a zero fraction into an empty string', () => {
    expect(formatAmount('0.00000000')).toBe('0')
  })
})

describe('formatMoney', () => {
  it('joins amount and currency', () => {
    expect(formatMoney('0.07500000', 'BTC')).toBe('0.075 BTC')
  })

  it('omits a missing currency label rather than printing undefined', () => {
    expect(formatMoney('1.5')).toBe('1.5')
  })
})

describe('parseDate', () => {
  it('treats a naive timestamp as UTC', () => {
    // SQLite drops the offset; without the Z this would be read as local time.
    const naive = parseDate('2026-08-05T12:00:00')
    const explicit = parseDate('2026-08-05T12:00:00Z')
    expect(naive.getTime()).toBe(explicit.getTime())
  })

  it('respects an explicit offset', () => {
    expect(parseDate('2026-08-05T12:00:00+02:00').toISOString()).toBe(
      '2026-08-05T10:00:00.000Z'
    )
  })

  it('returns null for junk', () => {
    expect(parseDate('')).toBeNull()
    expect(parseDate('not a date')).toBeNull()
  })
})

describe('timeRemaining', () => {
  it('reports days, hours and minutes', () => {
    const inDays = new Date(Date.now() + 3 * 86400000).toISOString()
    expect(timeRemaining(inDays)).toBe('3 days left')

    const inHours = new Date(Date.now() + 5 * 3600000).toISOString()
    expect(timeRemaining(inHours)).toBe('5 hours left')
  })

  it('singularises', () => {
    const inOneDay = new Date(Date.now() + 86400000 + 60000).toISOString()
    expect(timeRemaining(inOneDay)).toBe('1 day left')
  })

  it('says expired rather than counting backwards', () => {
    expect(timeRemaining(new Date(Date.now() - 1000).toISOString())).toBe('Expired')
  })
})

describe('isNewDay', () => {
  // Day separators follow the *viewer's* local day, not UTC — a message at
  // 23:00 UTC is not "yesterday" to a reader for whom it is still afternoon.
  // The fixtures are therefore built in local time.
  const localIso = (day, hour) =>
    new Date(2026, 7, day, hour, 0, 0).toISOString()

  it('detects a local date boundary between messages', () => {
    expect(isNewDay(localIso(4, 23), localIso(5, 1))).toBe(true)
    expect(isNewDay(localIso(5, 9), localIso(5, 17))).toBe(false)
  })

  it('treats the first message as a new day', () => {
    expect(isNewDay(undefined, localIso(5, 9))).toBe(true)
  })
})

describe('formatBytes', () => {
  it('scales the unit', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(2048)).toBe('2 KB')
    expect(formatBytes(5 * 1024 * 1024)).toBe('5.0 MB')
  })

  it('renders zero rather than an empty string', () => {
    expect(formatBytes(0)).toBe('0 B')
  })
})
