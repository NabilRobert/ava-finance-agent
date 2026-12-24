// The assets helpers (lib/holdingUnits, holdingLines, worthHistory, holdingForm,
// holdingDeletion, pages): a holding's own amount and price as people read them, what they
// type read back, the share of each kind, the history sentence, the Add form's checks and
// Yosan's refusals, the delete steps' numbers and word, and the Assets item's place in the nav.
import { describe, expect, it } from 'vitest'
import { i18n } from '@/i18n'
import { ApiError } from '@/lib/api'
import type { HoldingDetail } from '@/lib/assets'
import { isDeleteWord, monthsOfHistory } from '@/lib/holdingDeletion'
import {
  MAX_DESCRIPTION_LENGTH,
  MAX_NAME_LENGTH,
  checkNewHolding,
  emptyForm,
  kindsForUnit,
  problemOf,
  rateFromInput,
  withKind,
} from '@/lib/holdingForm'
import { kindShares, lineMarks, purchaseText } from '@/lib/holdingLines'
import { formatOwnAmount, formatUnitPrice, minorFromInput } from '@/lib/holdingUnits'
import { SIDEBAR, listedFor } from '@/lib/pages'
import { historySummary } from '@/lib/worthHistory'
import { aLine, aWorth } from './assetsFixtures'

const t = i18n.global.t as (key: string, params?: Record<string, unknown>) => string

describe("a holding's own amount", () => {
  it('writes grams of gold with only the digits it has', () => {
    expect(formatOwnAmount(7500, 'XAU', 'id')).toBe('7,5 g')
  })

  it('writes a foreign currency with its symbol and cents', () => {
    expect(formatOwnAmount(50000, 'USD', 'id')).toBe('US$500,00')
  })

  it('writes rupiah as every other rupiah amount', () => {
    expect(formatOwnAmount(24_500_000, 'IDR', 'en')).toBe('Rp24.500.000')
  })

  it('writes a price whole from 100 up, and a small one with its cents', () => {
    expect(formatUnitPrice('1642350.00', 'IDR', 'XAU')).toBe('Rp1.642.350/g')
    expect(formatUnitPrice('16215.40', 'IDR', 'USD')).toBe('Rp16.215/US$')
    expect(formatUnitPrice('21.35', 'JPY', 'CNY')).toContain('21.35')
  })

  // A rupiah is worth less than a hundredth of a yen: cents alone would show ¥0.01/Rp.
  it('writes a price below one with its first significant digits', () => {
    expect(formatUnitPrice('0.0094', 'JPY', 'IDR')).toBe('¥0.0094/Rp')
    expect(formatUnitPrice('0.009412', 'JPY', 'IDR')).toBe('¥0.00941/Rp')
  })
})

describe('an amount typed into the form', () => {
  it('reads grams with the interface language’s decimal mark', () => {
    expect(minorFromInput('7,5', 'XAU', 'id')).toBe(7500)
    expect(minorFromInput('7.5', 'XAU', 'en')).toBe(7500)
  })

  it('reads dollars into cents', () => {
    expect(minorFromInput('1,250.5', 'USD', 'en')).toBe(125050)
  })

  it('refuses more digits than the unit has, and nothing at all', () => {
    expect(minorFromInput('1.005', 'USD', 'en')).toBeNull()
    expect(minorFromInput('0', 'XAU', 'en')).toBeNull()
  })

  it('refuses an amount whose minor units pass the largest exact number', () => {
    expect(minorFromInput('90071992547409.91', 'USD', 'en')).toBe(Number.MAX_SAFE_INTEGER)
    expect(minorFromInput('90071992547409.93', 'USD', 'en')).toBeNull()
  })

  // The phone's decimal keyboard shows its region's mark, not the app language's.
  it('reads a lone mark before a short fraction as the decimal mark, in any language', () => {
    expect(minorFromInput('0.5', 'XAU', 'id')).toBe(500)
    expect(minorFromInput('7.5', 'XAU', 'id')).toBe(7500)
    expect(minorFromInput('2,5', 'XAU', 'en')).toBe(2500)
    expect(minorFromInput('1.250,5', 'USD', 'en')).toBe(125050)
  })

  it('still reads the language’s groups of three as thousands', () => {
    expect(minorFromInput('1.000', 'XAU', 'id')).toBe(1_000_000)
    expect(minorFromInput('1,250', 'USD', 'en')).toBe(125_000)
  })

  it('refuses marks that are neither groups of three nor one decimal mark', () => {
    expect(minorFromInput('1.2.3', 'XAU', 'id')).toBeNull()
    expect(minorFromInput('1,2,3', 'XAU', 'en')).toBeNull()
  })
})

describe('the breakdown by kind', () => {
  const worth = aWorth([
    aLine({ holding_id: 'a', kind: 'property', value: 820 }),
    aLine({ holding_id: 'b', kind: 'savings', value: 180 }),
    aLine({ holding_id: 'c', kind: 'silver', value: null }),
    aLine({ holding_id: 'd', side: 'owed', kind: 'loan', value: 300 }),
  ])

  it('gives each owned kind its share of what is owned, biggest first', () => {
    const owned = kindShares(worth).filter((share) => share.side === 'owned')
    expect(owned.map((share) => [share.kind, share.percent])).toEqual([
      ['property', 82],
      ['savings', 18],
    ])
  })

  it('shows what is owed below zero, with its share of what is owed', () => {
    const owed = kindShares(worth).find((share) => share.side === 'owed')
    expect(owed).toMatchObject({ kind: 'loan', value: -300, percent: 100 })
  })
})

describe("a line's marks", () => {
  it('says an estimate grows by the person’s own rate', () => {
    const marks = lineMarks(aLine({ is_estimate: true, yearly_rate_bps: -1500 }), t, 'en')
    expect(marks.map((mark) => mark.text)).toEqual(['Estimate (your rate −15%/yr)'])
  })

  it('says how old a stale price is', () => {
    const line = aLine({ is_stale: true, price_at: '2026-12-10T06:00:00Z' })
    expect(lineMarks(line, t, 'en', new Date('2026-12-14T07:00:00Z'))[0]?.text).toBe('Price from 4 days ago')
  })

  it('says when there is no price yet', () => {
    expect(lineMarks(aLine({ value: null }), t, 'en').map((mark) => mark.kind)).toEqual(['noPrice'])
  })
})

describe('the history sentence', () => {
  const point = (day: string, net: number) => ({ day, owned: net, owed: 0, net, excluded: 0 })

  it('says where it started, where it is today and the change between', () => {
    const points = [point('2026-03-31', 341_200_000), point('2026-12-14', 378_300_000)]
    expect(historySummary(points, t, 'en', 'IDR')).toBe('Rp341.2m in March, Rp378.3m today (+11%)')
  })

  it('gives no change from a start of nothing', () => {
    const points = [point('2026-03-31', 0), point('2026-12-14', 5_000_000)]
    expect(historySummary(points, t, 'en', 'IDR')).toBe('Rp0 in March, Rp5m today')
  })

  it('says only today when there is one point', () => {
    expect(historySummary([point('2026-12-14', 5_000_000)], t, 'en', 'IDR')).toBe('Rp5m today')
  })
})

describe('the change since buying', () => {
  const detail = {
    side: 'owned',
    purchase_price_minor: 12_000_000,
    purchase_currency: 'IDR',
    purchase_on: '2025-01-15',
    line: aLine({ value: 16_423_500 }),
  } as HoldingDetail

  it('compares today’s value with the price paid, to one decimal', () => {
    expect(purchaseText(detail, t, 'en', 'IDR')).toBe('Bought for Rp12.000.000 in Jan 2025, now Rp16.423.500 (+36.9%)')
  })

  it('only says what was paid when it was paid in another currency', () => {
    const inDollars = { ...detail, purchase_currency: 'USD', purchase_price_minor: 80000 }
    expect(purchaseText(inDollars, t, 'en', 'IDR')).toBe('Bought for US$800.00 in Jan 2025')
  })
})

describe('the Add form', () => {
  const filled = { ...withKind(emptyForm('IDR'), 'property', 'IDR'), name: 'Land', amount: '300.000.000' }

  it('reads a yearly rate in percent into basis points', () => {
    expect(rateFromInput('+8')).toBe(800)
    expect(rateFromInput('−15')).toBe(-1500)
    expect(rateFromInput('8,25')).toBe(825)
  })

  it('refuses a rate past ±50% on its field', () => {
    expect(checkNewHolding({ ...filled, yearlyRate: '-60' }, 'id').errors).toEqual({ yearlyRate: 'assets.errors.rate' })
  })

  // Yosan keeps amounts in a BIGINT, but JavaScript already loses digits past 2^53.
  it('refuses an amount too big to keep exactly on its field', () => {
    const dollars = { ...withKind(emptyForm('IDR'), 'foreign_currency', 'IDR'), name: 'Cash', unit: 'USD' }
    const huge = '100000000000000000'
    expect(checkNewHolding({ ...dollars, amount: huge }, 'en').errors).toEqual({ amount: 'assets.errors.amount' })
    expect(checkNewHolding({ ...filled, purchasePrice: huge }, 'en').errors).toEqual({
      purchasePrice: 'assets.errors.price',
    })
  })

  it('asks for a kind, a name and an amount', () => {
    expect(Object.keys(checkNewHolding(emptyForm('IDR'), 'id').errors).sort()).toEqual(['amount', 'kind', 'name'])
  })

  it('sends the holding with the optional fields filled in', () => {
    const holding = checkNewHolding({ ...filled, yearlyRate: '8', purchaseOn: '2020-06-01' }, 'id').value
    expect(holding).toEqual({
      side: 'owned',
      kind: 'property',
      name: 'Land',
      unit: 'IDR',
      amount_minor: 300_000_000,
      purchase_on: '2020-06-01',
      yearly_rate_bps: 800,
    })
  })

  it('sends a description trimmed', () => {
    const holding = checkNewHolding({ ...filled, description: '  tanah di Bogor, warisan ' }, 'id').value
    expect(holding).toMatchObject({ description: 'tanah di Bogor, warisan' })
  })

  it('refuses a description past its limit on its field', () => {
    const long = 'x'.repeat(MAX_DESCRIPTION_LENGTH + 1)
    expect(checkNewHolding({ ...filled, description: long }, 'id').errors).toEqual({
      description: 'assets.errors.description',
    })
  })

  // An emoji is one character to Yosan (Python, Postgres) but two UTF-16 units to JavaScript.
  it('counts a name and description in characters, as Yosan does', () => {
    const emoji = '💰'
    const form = { ...filled, name: emoji.repeat(MAX_NAME_LENGTH), description: emoji.repeat(MAX_DESCRIPTION_LENGTH) }
    expect(checkNewHolding(form, 'id').errors).toEqual({})
  })

  it('counts gold in grams of gold once gold is picked', () => {
    expect(withKind(emptyForm('IDR'), 'gold', 'IDR').unit).toBe('XAU')
  })

  it('goes back to the home currency when a metal kind is swapped for cash', () => {
    const gold = withKind(emptyForm('JPY'), 'gold', 'JPY')
    expect(withKind(gold, 'cash', 'JPY').unit).toBe('JPY')
  })

  it('offers foreign currency only in a currency other than the home one', () => {
    expect(withKind(emptyForm('IDR'), 'foreign_currency', 'IDR').unit).toBe('JPY')
    expect(kindsForUnit('IDR', 'IDR')).not.toContain('foreign_currency')
  })
})

describe("Yosan's refusals", () => {
  it('land on the field they are about', () => {
    expect(problemOf(new ApiError(422, 'rate_out_of_range'))).toMatchObject({ field: 'yearlyRate' })
  })

  it('say a card number may be in the name or the description, on no one field', () => {
    const problem = problemOf(new ApiError(422, 'sensitive_number'))
    expect(problem.field).toBeUndefined()
    expect(problem.message).toContain(i18n.global.t('assets.form.description').toLowerCase())
  })

  it('say the limit when there are too many holdings', () => {
    expect(problemOf(new ApiError(409, 'too_many_holdings')).message).toContain('100')
  })

  it('say a date can’t be in the future', () => {
    expect(problemOf(new ApiError(422, 'in_the_future')).message).toBe('The date can’t be after today.')
  })
})

describe('the delete steps', () => {
  it('count the months of history, both ends included', () => {
    expect(monthsOfHistory('2026-03-15', '2026-12-14')).toBe(10)
  })

  it('take the word in any case, but only the person’s word', () => {
    expect(isDeleteWord(' hapus ', 'HAPUS')).toBe(true)
    expect(isDeleteWord('DELETE', 'HAPUS')).toBe(false)
  })
})

describe('the Assets item in the navigation', () => {
  const person = { isApproved: true, isAdmin: false }

  it('is hidden until assets are switched on', () => {
    expect(listedFor({ ...person, hasAssets: false }, SIDEBAR).map((page) => page.name)).not.toContain('assets')
  })

  it('shows once they are on', () => {
    expect(listedFor({ ...person, hasAssets: true }, SIDEBAR).map((page) => page.name)).toContain('assets')
  })
})
