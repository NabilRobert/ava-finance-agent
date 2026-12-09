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

export function average(values: number[]): number {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0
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

// The day of the week with the most income over these days (0 = Sunday), or null if none.
export function busiestWeekday(days: DayTotal[]): number | null {
  const byWeekday = new Array<number>(7).fill(0)
  for (const day of days) byWeekday[new Date(`${day.date}T00:00:00Z`).getUTCDay()]! += day.income
  const most = Math.max(...byWeekday)
  return most > 0 ? byWeekday.indexOf(most) : null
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
