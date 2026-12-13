// Wawasan's figures for a span, from what Yosan already summed (GET /api/entries/totals
// and /api/entries/highlights): totals per direction, the share of income kept, money per
// day and per weekday, and changes against another span. One currency at a time (D39).
import { daysIn, type DayRange } from './dateRange'
import type { CategoryTotal, Entry, EntryCount, WeekdayTotal } from './types'

export const WEEKDAYS = 7

// Everything in one direction and currency, summed over the categories.
export function directionTotal(rows: CategoryTotal[], direction: Entry['direction'], currency: string): number {
  let total = 0
  for (const row of rows) {
    if (row.direction === direction && row.currency === currency) total += row.total_minor
  }
  return total
}

// How much of the income was left over, as a whole percent; null with no income to divide by.
export function keptShare(income: number, spending: number): number | null {
  if (income <= 0) return null
  return Math.round(((income - spending) / income) * 100)
}

// The change from `before` to `now` as a whole percent; null when there's nothing before.
export function percentChange(now: number, before: number): number | null {
  if (!before) return null
  return Math.round(((now - before) / Math.abs(before)) * 100)
}

// The span's days up to today, for a per-day average: a span running into the future
// counts only the days lived so far, and one wholly ahead counts none.
export function daysSoFar(range: DayRange, today: string): number {
  if (range.from > today) return 0
  return daysIn({ from: range.from, to: range.to < today ? range.to : today })
}

// Rounded to a whole minor unit: rupiah and yen have no smaller coin to show.
export function perDay(total: number, days: number): number {
  return days > 0 ? Math.round(total / days) : 0
}

// Entries in the currency shown, both directions together.
export function entriesIn(counts: EntryCount[], currency: string): number {
  return counts.filter((row) => row.currency === currency).reduce((sum, row) => sum + row.entries, 0)
}

// Entries with no category in any currency: each one needs sorting, whatever its money.
export function uncategorisedIn(counts: EntryCount[]): number {
  return counts.reduce((sum, row) => sum + row.uncategorised, 0)
}

export function biggestOf(entries: Entry[], direction: Entry['direction'], currency: string): Entry[] {
  return entries.filter((entry) => entry.direction === direction && entry.currency === currency)
}

// Monday to Sunday, each weekday's total in one direction and currency.
export function weekdaySeries(rows: WeekdayTotal[], direction: Entry['direction'], currency: string): number[] {
  const series = new Array<number>(WEEKDAYS).fill(0)
  for (const row of rows) {
    if (row.direction === direction && row.currency === currency) series[row.weekday - 1] = row.total_minor
  }
  return series
}

// The weekday with the most money (0 is Monday), or null when every day has none.
export function busiestDay(series: number[]): number | null {
  const most = Math.max(0, ...series)
  return most > 0 ? series.indexOf(most) : null
}

// The category whose money moved most against the span compared with, and by how much
// (below zero when it fell); null when nothing moved. It says what drove the difference,
// where a per-day average only restated the total.
export function biggestChange(
  now: Map<string, number>,
  before: Map<string, number>,
): { category: string; change: number } | null {
  let biggest: { category: string; change: number } | null = null
  for (const category of new Set([...now.keys(), ...before.keys()])) {
    const change = (now.get(category) ?? 0) - (before.get(category) ?? 0)
    if (change !== 0 && Math.abs(change) > Math.abs(biggest?.change ?? 0)) biggest = { category, change }
  }
  return biggest
}

// The biggest category in a set of totals, or null when there are none.
export function topCategory(totals: Map<string, number>): string | null {
  let top: string | null = null
  let topTotal = 0
  for (const [label, total] of totals) {
    if (total > topTotal) [top, topTotal] = [label, total]
  }
  return top
}
