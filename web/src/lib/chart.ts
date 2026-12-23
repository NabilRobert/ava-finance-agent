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

// A character's average width as a share of the font size, for digits and "Rp" in semibold:
// the donut's middle, where an average over a long amount is close enough (CategoryDonut).
export const AMOUNT_GLYPH = 0.62

// A character's widest likely width as a share of the font size, so a chart label never runs
// out of its room: a CJK character (万, 億, 兆) is a full em, and digits, Latin and
// punctuation stay under 0.75 (a 0 is 0.73 em in Plus Jakarta Sans, the app's font).
const CJK_GLYPH = 1
const NARROW_GLYPH = 0.75
const CJK = /[\u3000-\u9fff]/

// How wide `text` can be at `fontSize`, in the same units as the font size (PaceChart).
export function textWidth(text: string, fontSize: number): number {
  let ems = 0
  for (const character of text) ems += CJK.test(character) ? CJK_GLYPH : NARROW_GLYPH
  return ems * fontSize
}

// A label beside a point on a chart: its box across, its text's baseline, and the point's
// height, all in the chart's own units (y grows downwards, as in SVG).
export interface PointLabel {
  left: number
  right: number
  baseline: number
  pointY: number
}

const LABEL_GAP = 4 // the least space between two labels, above and below
const UNDER_POINT_GAP = 8 // from a point to the top of a label put under it

// Two labels' baselines, moved apart when their boxes would overlap (two totals near the
// month's end, say): the lower point's label goes under its point, or, with no room under it
// above `bottom`, the higher point's label goes up over the other.
export function apartBaselines(
  first: PointLabel,
  second: PointLabel,
  fontSize: number,
  bottom: number,
): [number, number] {
  const isAcross = first.left < second.right && second.left < first.right
  const isLevel = Math.abs(first.baseline - second.baseline) < fontSize + LABEL_GAP
  if (!isAcross || !isLevel) return [first.baseline, second.baseline]
  const isFirstLower = first.pointY >= second.pointY
  const lower = isFirstLower ? first : second
  const higher = isFirstLower ? second : first
  const underLower = lower.pointY + UNDER_POINT_GAP + fontSize
  const lowerBaseline = underLower <= bottom ? underLower : lower.baseline
  const higherBaseline =
    underLower <= bottom ? higher.baseline : Math.max(fontSize, lower.baseline - fontSize - LABEL_GAP)
  return isFirstLower ? [lowerBaseline, higherBaseline] : [higherBaseline, lowerBaseline]
}
