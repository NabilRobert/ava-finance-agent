// Wawasan's figures for a span, from what Yosan already summed (GET /api/entries/totals
// and /api/entries/highlights): totals per direction, the share of income kept, money per
// day and per weekday, and changes against another span. One currency at a time (D39).
import type { Translate } from './holdingLines'
import { percentText, ratioPercent, sharePercents } from './shares'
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

// The month's spending and what's left, each as words about a share of income: "64% of
// income" and "Kept 36% of income". Within income the two are parts of it (lib/shares.ts),
// so they make 100, a little spending reads "<1%", never 0%, and only spending nothing
// keeps 100%. Past income, spending reads past 100% and the outcome says it in words,
// "Over income by 12%", not with a minus sign. Both null with no income, so nothing
// divides by zero.
export interface IncomeShareWords {
  spent: string | null
  outcome: string | null
}

export function incomeShareWords(income: number, spending: number, t: Translate): IncomeShareWords {
  if (income <= 0) return { spent: null, outcome: null }
  if (spending > income) {
    const spent = ratioPercent(spending, income) ?? 0
    const over = ratioPercent(spending - income, income) ?? 0
    return {
      spent: t('highlights.spentOfIncome', { pct: percentText(spent, t) }),
      outcome: t('highlights.overBy', { pct: percentText(over, t) }),
    }
  }
  const parts = [
    { value: spending, group: 'spent' },
    { value: income - spending, group: 'kept' },
  ]
  const [spent = 0, kept = 0] = sharePercents(parts).parts
  return {
    spent: t('highlights.spentOfIncome', { pct: percentText(spent, t) }),
    outcome: t('highlights.kept', { pct: percentText(kept, t) }),
  }
}

// The change from `before` to `now` as a whole percent; null when there's nothing before.
export function percentChange(now: number, before: number): number | null {
  if (!before) return null
  return Math.round(((now - before) / Math.abs(before)) * 100)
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

// One entry's share of all of them, in whole percent: the busiest weekday's share of the
// turnover. 0 when there is nothing at all.
export function shareOf(values: number[], index: number): number {
  const total = values.reduce((sum, value) => sum + value, 0)
  return total > 0 ? Math.round(((values[index] ?? 0) / total) * 100) : 0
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
