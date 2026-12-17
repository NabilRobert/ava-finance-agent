import { describe, expect, it } from 'vitest'
import { slicesOf, toggled, totalsByCategory } from '@/lib/categories'
import { lastDayOf, shortDate } from '@/lib/month'
import { BOTTOM_BAR, MORE, PAGES, SIDEBAR, landingFor, listedFor, pagesFor } from '@/lib/pages'
import type { Entry } from '@/lib/types'

function spent(category: string | null, amount: number): Entry {
  return {
    entry_id: `${category}-${amount}`,
    transaction_name: 'x',
    amount_minor: amount,
    currency: 'IDR',
    occurred_on: '2026-12-01',
    direction: 'spending',
    category,
  }
}

describe('who may open which page', () => {
  it('only the admin sees Admin', () => {
    const names = PAGES.map((page) => page.name)
    expect(pagesFor({ isApproved: true, isAdmin: false }, names).map((p) => p.name)).not.toContain('admin')
    expect(pagesFor({ isApproved: true, isAdmin: true }, names).map((p) => p.name)).toContain('admin')
  })

  it('a phone reaches Tambah from More, as its bottom bar has no add button', () => {
    const person = { isApproved: true, isAdmin: false }
    expect(BOTTOM_BAR).not.toContain('add')
    expect(pagesFor(person, MORE).map((p) => p.name)[0]).toBe('add')
  })

  it('the Google Sheet is in the sidebar and More even while assets are off', () => {
    const assetsOff = { isApproved: true, isAdmin: false, hasAssets: false }
    expect(listedFor(assetsOff, SIDEBAR).map((p) => p.name)).toContain('sheet')
    expect(listedFor(assetsOff, MORE).map((p) => p.name)).toContain('sheet')
  })

  it('a waiting admin lands on Admin, everyone else on Home', () => {
    expect(landingFor({ isApproved: false, isAdmin: true })).toBe('/admin')
    expect(landingFor({ isApproved: true, isAdmin: false })).toBe('/')
  })
})

describe('spending by category', () => {
  const spendingSlices = (entries: Entry[], maxSlices?: number) =>
    slicesOf(totalsByCategory(entries), new Set(), maxSlices)

  it('splits spending into shares, biggest first, arcs end to end', () => {
    const slices = spendingSlices([spent('Makan', 300), spent('Transport', 100)])
    expect(slices.map((s) => [s.label, s.share, s.startsAt])).toEqual([
      ['Makan', 0.75, 0],
      ['Transport', 0.25, 0.75],
    ])
  })

  it('folds the smallest categories and uncategorised spending into one Lainnya', () => {
    const entries = [100, 90, 80, 70, 60, 50].map((amount, index) => spent(`C${index}`, amount))
    const slices = spendingSlices([...entries, spent(null, 5)], 5)
    expect(slices.map((s) => s.label)).toEqual(['C0', 'C1', 'C2', 'C3', 'Lainnya'])
    expect(slices.at(-1)?.total).toBe(60 + 50 + 5)
  })

  it('keeps every category when they all fit', () => {
    const slices = spendingSlices(
      [100, 90, 80, 70, 60].map((amount, index) => spent(`C${index}`, amount)),
      5,
    )
    expect(slices.map((s) => s.label)).toEqual(['C0', 'C1', 'C2', 'C3', 'C4'])
  })

  it('a click hides a shown category and shows a hidden one', () => {
    const hidden = toggled(new Set(['Makan']), 'Transport')
    expect([...hidden]).toEqual(['Makan', 'Transport'])
    expect([...toggled(hidden, 'Makan')]).toEqual(['Transport'])
  })

  it('ignores income', () => {
    expect(spendingSlices([{ ...spent('Gaji', 500), direction: 'income' }])).toEqual([])
  })
})

describe('months', () => {
  it('knows the last day, leap years included', () => {
    expect(lastDayOf('2028-02')).toBe('2028-02-29')
  })
})

describe('short dates', () => {
  it('reads as day and month, without shifting a day', () => {
    expect(shortDate('2026-12-05')).toBe('5 Dec')
  })
})
