// Numbers for the monthly charts: one value per month, months with nothing as 0.

import type { Entry, MonthTotal, PeriodTotal } from './types'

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

// Each month's total in one direction and one currency, in the months' order (D39: rupiah
// and yen are never added together).
export function seriesFor(totals: MonthTotal[], months: string[], direction: string, currency = 'IDR'): number[] {
  const byMonth = new Map<string, number>()
  for (const total of totals) {
    if (total.direction === direction && total.currency === currency) byMonth.set(total.month, total.total_minor)
  }
  return months.map((month) => byMonth.get(month) ?? 0)
}

// The same for any grain: each period's total, in the periods' order.
export function periodSeries(totals: PeriodTotal[], periods: string[], direction: string, currency = 'IDR'): number[] {
  const byPeriod = new Map<string, number>()
  for (const total of totals) {
    if (total.direction === direction && total.currency === currency) byPeriod.set(total.period, total.total_minor)
  }
  return periods.map((period) => byPeriod.get(period) ?? 0)
}

const DAY_MS = 86_400_000

export interface DayTotal {
  date: string // YYYY-MM-DD
  income: number
  spending: number
}

// The last `count` days up to `lastDay`, each with its rupiah income and spending.
export function dailyTotals(entries: Entry[], lastDay: string, count: number): DayTotal[] {
  const days: DayTotal[] = []
  const end = new Date(`${lastDay}T00:00:00Z`).getTime()
  for (let back = count - 1; back >= 0; back--) {
    days.push({ date: new Date(end - back * DAY_MS).toISOString().slice(0, 10), income: 0, spending: 0 })
  }
  for (const entry of entries) {
    const day = days.find((d) => d.date === entry.occurred_on)
    if (day) day[entry.direction] += entry.amount_minor
  }
  return days
}

// Income per day of the week over these days, Sunday first (0 = Sunday).
export function incomeByWeekday(days: DayTotal[]): number[] {
  const byWeekday = new Array<number>(7).fill(0)
  for (const day of days) byWeekday[new Date(`${day.date}T00:00:00Z`).getUTCDay()]! += day.income
  return byWeekday
}

// Spending added up day by day through a month ("2026-12"), for days 1 to lastDay: the pace
// chart's line. totals are a range's per-day totals (grain "day").
export function runningTotals(totals: PeriodTotal[], month: string, lastDay: number, currency = 'IDR'): number[] {
  const byDay = new Map<string, number>()
  for (const total of totals) {
    if (total.direction !== 'spending' || total.currency !== currency) continue
    byDay.set(total.period, (byDay.get(total.period) ?? 0) + total.total_minor)
  }
  const running: number[] = []
  let sum = 0
  for (let day = 1; day <= lastDay; day += 1) {
    sum += byDay.get(`${month}-${String(day).padStart(2, '0')}`) ?? 0
    running.push(sum)
  }
  return running
}

// Round steps for a chart's grid: 1, 2 or 5 times a power of ten, else the next power.
const ROUND_MULTIPLES = [1, 2, 5]

// The grid's step, so that `lines` grid lines from zero reach `highest`: the line never runs
// above the chart. A round step below the need (5 for a top of 20 in three steps) would stop
// the grid at 15 and cut the line off; the step is never below 1 (whole rupiah or yen).
export function axisStep(highest: number, lines: number): number {
  const needed = Math.max(highest, 1) / Math.max(lines - 1, 1)
  const power = 10 ** Math.max(0, Math.floor(Math.log10(needed)))
  for (const multiple of ROUND_MULTIPLES) {
    if (multiple * power >= needed) return multiple * power
  }
  return 10 * power
}

// A character's average width as a share of the font size, for digits and "Rp" in semibold.
// Generous, so a label sized with it errs towards fitting (CategoryDonut, PaceChart).
export const AMOUNT_GLYPH = 0.62

// About how wide `text` is at `fontSize`, in the same units as the font size.
export function textWidth(text: string, fontSize: number): number {
  return text.length * fontSize * AMOUNT_GLYPH
}
