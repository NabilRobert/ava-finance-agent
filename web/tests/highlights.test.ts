// Wawasan's figures for a span (lib/highlights.ts) and the spans it compares with
// (lib/dateRange.ts): a year earlier, cut at today, and the same length as another.
import { describe, expect, it } from 'vitest'
import { cutAtToday, periodYearEarlier, sameLengthAs, yearEarlier } from '@/lib/dateRange'
import {
  biggestChange,
  busiestDay,
  daysSoFar,
  keptShare,
  percentChange,
  perDay,
  topCategory,
  uncategorisedIn,
  weekdaySeries,
} from '@/lib/highlights'

describe('the span a year earlier', () => {
  it('moves each day back a year, and a leap day to the 28th', () => {
    expect(yearEarlier({ from: '2028-02-01', to: '2028-02-29' })).toEqual({ from: '2027-02-01', to: '2027-02-28' })
  })

  it('names the same bar a year earlier at every grain', () => {
    expect(periodYearEarlier('2026-12-08', 'day')).toBe('2025-12-08')
    expect(periodYearEarlier('2026-12', 'month')).toBe('2025-12')
    expect(periodYearEarlier('2026', 'year')).toBe('2025')
  })
})

describe('comparing only the days lived so far', () => {
  it('cuts a span running into the future at today', () => {
    expect(cutAtToday({ from: '2026-12-01', to: '2026-12-31' }, '2026-12-09')).toEqual({
      from: '2026-12-01',
      to: '2026-12-09',
    })
  })

  it('leaves a past span and a span wholly ahead as they are', () => {
    const past = { from: '2026-11-01', to: '2026-11-30' }
    const ahead = { from: '2027-01-01', to: '2027-01-31' }
    expect(cutAtToday(past, '2026-12-09')).toEqual(past)
    expect(cutAtToday(ahead, '2026-12-09')).toEqual(ahead)
  })

  it('takes as many first days as the other span has, never past its end', () => {
    const november = { from: '2026-11-01', to: '2026-11-30' }
    expect(sameLengthAs(november, { from: '2026-12-01', to: '2026-12-09' })).toEqual({
      from: '2026-11-01',
      to: '2026-11-09',
    })
    expect(sameLengthAs(november, { from: '2026-12-01', to: '2026-12-31' }).to).toBe('2026-11-30')
  })

  it('counts a span ahead of today as no days, so its average is zero', () => {
    expect(daysSoFar({ from: '2026-12-01', to: '2026-12-31' }, '2026-12-09')).toBe(9)
    expect(daysSoFar({ from: '2027-01-01', to: '2027-01-31' }, '2026-12-09')).toBe(0)
    expect(perDay(1_000, 0)).toBe(0)
  })
})

describe('the summary figures', () => {
  it('rounds money per day to a whole rupiah', () => {
    expect(perDay(668_500, 9)).toBe(74_278)
  })

  it('has no share kept, and no change, with nothing to divide by', () => {
    expect(keptShare(0, 50_000)).toBeNull()
    expect(keptShare(1_000_000, 770_000)).toBe(23)
    expect(percentChange(120, 0)).toBeNull()
    expect(percentChange(-50, 100)).toBe(-150)
  })

  it('counts entries with no category in every currency', () => {
    const counts = [
      { direction: 'spending', currency: 'IDR', entries: 9, uncategorised: 2 },
      { direction: 'spending', currency: 'JPY', entries: 3, uncategorised: 1 },
    ]
    expect(uncategorisedIn(counts)).toBe(3)
  })

  it('picks the biggest category, or none when there are no totals', () => {
    expect(
      topCategory(
        new Map([
          ['Makan', 10],
          ['Belanja', 30],
        ]),
      ),
    ).toBe('Belanja')
    expect(topCategory(new Map())).toBeNull()
  })
})

describe('the category that changed most', () => {
  const before = new Map([
    ['Makan', 300_000],
    ['Transport', 200_000],
  ])

  it('is the biggest move either way, with its sign', () => {
    const now = new Map([
      ['Makan', 350_000],
      ['Transport', 50_000],
    ])
    expect(biggestChange(now, before)).toEqual({ category: 'Transport', change: -150_000 })
  })

  it('counts a category new to this span, or gone from it', () => {
    expect(biggestChange(new Map([['Sewa', 900_000]]), before)).toEqual({ category: 'Sewa', change: 900_000 })
    expect(biggestChange(new Map([['Makan', 300_000]]), before)).toEqual({ category: 'Transport', change: -200_000 })
  })

  it('is nothing when no category moved', () => {
    expect(biggestChange(before, before)).toBeNull()
  })
})

describe('money per weekday', () => {
  const rows = [
    { weekday: 1, direction: 'spending', currency: 'IDR', total_minor: 15_000 },
    { weekday: 7, direction: 'spending', currency: 'IDR', total_minor: 3_000 },
    { weekday: 2, direction: 'spending', currency: 'JPY', total_minor: 99_000 },
  ]

  it('lays out Monday to Sunday in one currency, with empty days as zero', () => {
    expect(weekdaySeries(rows, 'spending', 'IDR')).toEqual([15_000, 0, 0, 0, 0, 0, 3_000])
  })

  it('names the busiest day, or none when nothing was spent', () => {
    expect(busiestDay([0, 4, 9, 1, 0, 0, 0])).toBe(2)
    expect(busiestDay([0, 0, 0, 0, 0, 0, 0])).toBeNull()
  })
})
