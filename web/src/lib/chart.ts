// Numbers for the monthly charts: one value per month, months with nothing as 0.

import type { MonthTotal } from './types'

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

// Each month's rupiah total in one direction, in the months' order.
export function seriesFor(totals: MonthTotal[], months: string[], direction: string): number[] {
  const byMonth = new Map<string, number>()
  for (const total of totals) {
    if (total.direction === direction && total.currency === 'IDR') byMonth.set(total.month, total.total_minor)
  }
  return months.map((month) => byMonth.get(month) ?? 0)
}

export function average(values: number[]): number {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0
}
