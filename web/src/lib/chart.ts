// The spending chart's numbers: one bar per month, months with nothing shown as 0.

import type { MonthTotal } from './types'

export interface Bar {
  month: string // YYYY-MM
  total: number
  heightPercent: number // of the tallest bar
}

// "2026-01" and 3 → ["2026-01", "2026-02", "2026-03"].
export function monthsFrom(first: string, count: number): string[] {
  const [year = 0, month = 1] = first.split('-').map(Number)
  const months: string[] = []
  for (let offset = 0; offset < count; offset++) {
    const index = year * 12 + (month - 1) + offset
    months.push(`${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, '0')}`)
  }
  return months
}

export function barsFor(totals: MonthTotal[], since: string, count: number, direction = 'spending'): Bar[] {
  const byMonth = new Map<string, number>()
  for (const total of totals) {
    if (total.direction === direction && total.currency === 'IDR') byMonth.set(total.month, total.total_minor)
  }
  const months = monthsFrom(since.slice(0, 7), count)
  const tallest = Math.max(1, ...months.map((month) => byMonth.get(month) ?? 0))
  return months.map((month) => {
    const total = byMonth.get(month) ?? 0
    return { month, total, heightPercent: Math.round((total / tallest) * 100) }
  })
}
