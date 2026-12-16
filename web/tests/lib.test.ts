import { describe, expect, it } from 'vitest'
import { useBusyAction } from '@/lib/busyAction'
import { monthsFrom, seriesFor } from '@/lib/chart'
import { withoutCitations } from '@/lib/citations'
import { clockTime, entryTime, entryWhen, numericDate, shortDate } from '@/lib/month'
import { formatMoney, rupiahFromInput } from '@/lib/money'
import { signinTokenFrom } from '@/lib/signin'

describe('money', () => {
  it('writes rupiah with dots between thousands', () => {
    expect(formatMoney(35000)).toBe('Rp35.000')
  })

  it('reads typed rupiah amounts', () => {
    expect(rupiahFromInput('35.000')).toBe(35000)
    expect(rupiahFromInput('Rp 1.500.000')).toBe(1500000)
    expect(rupiahFromInput('35rb')).toBeNull()
    expect(rupiahFromInput('0')).toBeNull()
  })

  // Past Number.MAX_SAFE_INTEGER a typed figure would be saved as a different one.
  it('refuses a typed amount past the largest exact number', () => {
    expect(rupiahFromInput('9007199254740991')).toBe(Number.MAX_SAFE_INTEGER)
    expect(rupiahFromInput('9007199254740993')).toBeNull()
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

describe('when an entry was saved', () => {
  const sixDecember = '2026-12-06'
  const savedThatDay = new Date(2026, 11, 6, 14, 32).toISOString() // this device's 14:32

  it('shows the time beside the date when it was saved that day', () => {
    expect(entryWhen({ occurred_on: sixDecember, saved_at: savedThatDay }, 'en')).toBe(
      `${shortDate(sixDecember, 'en')}, ${clockTime(savedThatDay, 'en')}`,
    )
  })

  it('shows the date alone for an entry written in on a later day', () => {
    const savedLater = new Date(2026, 11, 8, 9, 0).toISOString()
    expect(entryWhen({ occurred_on: sixDecember, saved_at: savedLater }, 'en')).toBe(shortDate(sixDecember, 'en'))
  })

  it('shows the date alone for an entry kept before times were', () => {
    expect(entryWhen({ occurred_on: sixDecember, saved_at: null }, 'en')).toBe(shortDate(sixDecember, 'en'))
  })
  it('gives the time alone for the phone ledger, or none for a day with no time', () => {
    expect(entryTime({ occurred_on: sixDecember, occurred_time: '07:05', saved_at: null })).toBe('07:05')
    const savedLater = new Date(2026, 11, 8, 9, 0).toISOString()
    expect(entryTime({ occurred_on: sixDecember, saved_at: savedLater })).toBeNull()
  })

  it("shows the entry's own time when it has one, whenever it was saved", () => {
    const savedLater = new Date(2026, 11, 8, 9, 0).toISOString()
    const entry = { occurred_on: sixDecember, occurred_time: '19:30', saved_at: savedLater }
    expect(entryWhen(entry, 'en')).toBe(`${shortDate(sixDecember, 'en')}, 19:30`)
    expect(entryWhen(entry, 'id', 'numeric')).toBe('06/12/26, 19:30')
    expect(entryWhen(entry, 'en', 'withYear')).toBe('6 Dec 2026, 19:30')
    expect(entryWhen(entry, 'id', 'withYear')).toBe('6 Des 2026, 19:30')
  })

  it('writes the date as DD/MM/YY on the phone ledger, in every language', () => {
    expect(numericDate(sixDecember)).toBe('06/12/26')
    expect(entryWhen({ occurred_on: sixDecember, saved_at: null }, 'ja', 'numeric')).toBe('06/12/26')
    expect(entryWhen({ occurred_on: sixDecember, saved_at: savedThatDay }, 'id', 'numeric')).toBe(
      `06/12/26, ${clockTime(savedThatDay, 'id')}`,
    )
  })
})

describe('an action behind a button', () => {
  it('is busy only while its work runs', async () => {
    const action = useBusyAction()
    let finish = (): void => undefined
    const running = action.run(() => new Promise<void>((resolve) => (finish = resolve)))
    expect(action.isBusy.value).toBe(true)
    finish()
    expect(await running).toBe(true)
    expect(action.isBusy.value).toBe(false)
  })

  it('says why it failed in the given words, until the next try', async () => {
    const action = useBusyAction(() => 'That name is taken.')
    expect(await action.run(() => Promise.reject(new Error('409')))).toBe(false)
    expect(action.problem.value).toBe('That name is taken.')
    await action.run(() => Promise.resolve())
    expect(action.problem.value).toBe('')
  })
})
