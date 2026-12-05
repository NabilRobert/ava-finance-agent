import { describe, expect, it } from 'vitest'
import { average, monthsFrom, seriesFor } from '@/lib/chart'
import { withoutCitations } from '@/lib/citations'
import { formatMoney, rupiahFromInput } from '@/lib/money'
import { signinTokenFrom } from '@/lib/signin'

describe('money', () => {
  it('writes rupiah with dots between thousands', () => {
    expect(formatMoney(35000, 'IDR')).toBe('Rp35.000')
  })

  it('writes other currencies from minor units', () => {
    expect(formatMoney(1250, 'USD')).toBe('12.50 USD')
  })

  it('reads typed rupiah amounts', () => {
    expect(rupiahFromInput('35.000')).toBe(35000)
    expect(rupiahFromInput('Rp 1.500.000')).toBe(1500000)
    expect(rupiahFromInput('35rb')).toBeNull()
    expect(rupiahFromInput('0')).toBeNull()
  })
})

describe('citations', () => {
  it('are removed from what people read', () => {
    const answer = 'You spent Rp35.000 [entry:0b5f2c7e-1d2a-4c3b-9e8f-123456789abc] on coffee.'
    expect(withoutCitations(answer)).toBe('You spent Rp35.000 on coffee.')
  })
})

describe('the chart', () => {
  it('counts months across a year end', () => {
    expect(monthsFrom('2025-11', 3)).toEqual(['2025-11', '2025-12', '2026-01'])
  })

  it('gives each month its total in one direction', () => {
    const totals = [
      { month: '2026-01', direction: 'spending', currency: 'IDR', total_minor: 200 },
      { month: '2026-03', direction: 'spending', currency: 'IDR', total_minor: 100 },
      { month: '2026-03', direction: 'income', currency: 'IDR', total_minor: 999 },
    ]
    const months = monthsFrom('2026-01', 3)
    expect(seriesFor(totals, months, 'spending')).toEqual([200, 0, 100]) // income left out, gaps as 0
    expect(seriesFor(totals, months, 'income')).toEqual([0, 0, 999])
  })

  it('averages months, and an empty list as 0', () => {
    expect(average([200, 0, 100])).toBe(100)
    expect(average([])).toBe(0)
  })
})

describe('a sign-in link from the bot', () => {
  it('gives its token', () => {
    expect(signinTokenFrom('#signin=abcDEF123_-abcDEF123_-abcDEF12')).toBe('abcDEF123_-abcDEF123_-abcDEF12')
  })

  it('gives nothing for any other address', () => {
    expect(signinTokenFrom('')).toBeNull()
    expect(signinTokenFrom('#entries')).toBeNull()
    expect(signinTokenFrom('#signin=<script>')).toBeNull()
  })
})
