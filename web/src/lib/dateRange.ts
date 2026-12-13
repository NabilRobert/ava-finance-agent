// Ranges of days for Wawasan's filters, and for any page that picks a span of time: what a
// period is at each grain (a day, a month, a year), the periods inside a range, the range
// just before one, the quick ranges, and the cells a calendar shows. Days are ISO strings
// ("2026-12-08") read as UTC, so a day never shifts with the browser's time zone.
import { LOCALES, type Lang } from './preferences'

export type Grain = 'day' | 'month' | 'year'
export const GRAINS: Grain[] = ['day', 'month', 'year']

// From one day to another, both included.
export interface DayRange {
  from: string
  to: string
}

// One square in a calendar: a day, a month or a year, and the days it covers.
export interface RangeCell {
  key: string
  label: string
  from: string
  to: string
  isMuted?: boolean // a day from the month before or after, filling the week
}

// One bar per day stops at a year, as Yosan's route does (api_entry_totals.py).
export const MAX_DAYS_BY_DAY = 366
const MS_PER_DAY = 86_400_000
const KEY_LENGTH: Record<Grain, number> = { day: 10, month: 7, year: 4 }

function utc(iso: string): Date {
  return new Date(`${iso}T00:00:00Z`)
}

function isoOf(moment: Date): string {
  return moment.toISOString().slice(0, 10)
}

export function addDays(iso: string, days: number): string {
  return isoOf(new Date(utc(iso).getTime() + days * MS_PER_DAY))
}

export function daysIn(range: DayRange): number {
  return Math.round((utc(range.to).getTime() - utc(range.from).getTime()) / MS_PER_DAY) + 1
}

export function periodKey(iso: string, grain: Grain): string {
  return iso.slice(0, KEY_LENGTH[grain])
}

// The days a period covers: "2026-12" → 1 to 31 December.
export function periodBounds(key: string, grain: Grain): DayRange {
  if (grain === 'day') return { from: key, to: key }
  if (grain === 'year') return { from: `${key}-01-01`, to: `${key}-12-31` }
  const [year = 0, month = 1] = key.split('-').map(Number)
  const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate()
  return { from: `${key}-01`, to: `${key}-${String(lastDay).padStart(2, '0')}` }
}

// "2026-12" moved by some months: 1 → "2027-01", -12 → "2025-12".
export function shiftMonth(month: string, steps: number): string {
  const [year = 0, monthNumber = 1] = month.split('-').map(Number)
  return new Date(Date.UTC(year, monthNumber - 1 + steps, 1)).toISOString().slice(0, 7)
}

function nextPeriod(key: string, grain: Grain): string {
  return periodKey(addDays(periodBounds(key, grain).to, 1), grain)
}

// Every period the range touches, oldest first: the chart's bars.
export function periodsIn(range: DayRange, grain: Grain): string[] {
  const periods: string[] = []
  const last = periodKey(range.to, grain)
  for (let key = periodKey(range.from, grain); key <= last; key = nextPeriod(key, grain)) periods.push(key)
  return periods
}

// The period just before: November for December, 2025 for 2026.
export function previousPeriod(key: string, grain: Grain): string {
  return periodKey(addDays(periodBounds(key, grain).from, -1), grain)
}

// A range that is exactly one calendar year or month, as that period ("2026" or "2026-12"),
// else null: such a range is named and compared like a bar of that grain.
export function wholePeriodOf(range: DayRange): { key: string; grain: Grain } | null {
  for (const grain of ['year', 'month'] as const) {
    const key = periodKey(range.from, grain)
    if (sameRange(range, periodBounds(key, grain))) return { key, grain }
  }
  return null
}

// The same number of days, ending the day before: what a range is compared with.
export function previousRange(range: DayRange): DayRange {
  const to = addDays(range.from, -1)
  return { from: addDays(to, 1 - daysIn(range)), to }
}

// A span cut at today: what's been lived of it, so a comparison runs to the same day (9
// days of December against 9 days of November, not all of it). A span wholly ahead stays.
export function cutAtToday(range: DayRange, today: string): DayRange {
  if (range.from > today || range.to <= today) return range
  return { from: range.from, to: today }
}

// The first days of `range`, as many as `like` has: November's first 9 days for 1–9 December.
export function sameLengthAs(range: DayRange, like: DayRange): DayRange {
  const to = addDays(range.from, daysIn(like) - 1)
  return { from: range.from, to: to < range.to ? to : range.to }
}

// The same days a year earlier: what "vs a year ago" compares with. 29 February becomes
// the 28th, the last day February had that year.
export function yearEarlier(range: DayRange): DayRange {
  return { from: oneYearBack(range.from), to: oneYearBack(range.to) }
}

// The same period a year earlier: "2026-12-08" → "2025-12-08", "2026-12" → "2025-12".
export function periodYearEarlier(key: string, grain: Grain): string {
  if (grain === 'day') return oneYearBack(key)
  return `${Number(key.slice(0, 4)) - 1}${key.slice(4)}`
}

function oneYearBack(iso: string): string {
  const [year = 0, month = 1, day = 1] = iso.split('-').map(Number)
  const lastDay = new Date(Date.UTC(year - 1, month, 0)).getUTCDate()
  return isoOf(new Date(Date.UTC(year - 1, month - 1, Math.min(day, lastDay))))
}

export function ordered(first: string, second: string): DayRange {
  return first <= second ? { from: first, to: second } : { from: second, to: first }
}

// A grain that keeps the bars readable: days up to two months, months up to three years.
const DAYS_FOR_DAY_BARS = 62
const DAYS_FOR_MONTH_BARS = 3 * 366
const MONTHS_IN_YEAR = 12 // by month, the chart shows at least a year's bars, empty ones too
export function fittingGrain(range: DayRange): Grain {
  const days = daysIn(range)
  if (days <= DAYS_FOR_DAY_BARS) return 'day'
  return days <= DAYS_FOR_MONTH_BARS ? 'month' : 'year'
}

// Whether the bars at this grain would be too many for the chart (and Yosan refuses them).
export function isTooFine(range: DayRange, grain: Grain): boolean {
  return grain === 'day' && daysIn(range) > MAX_DAYS_BY_DAY
}

export type PresetKey = 'thisMonth' | 'lastMonth' | 'last3' | 'last6' | 'last12' | 'thisYear' | 'lastYear' | 'allTime'
export interface Preset {
  key: PresetKey
  range: DayRange
}

function monthsBack(today: string, count: number): DayRange {
  const thisMonth = periodKey(today, 'month')
  let first = thisMonth
  for (let step = 1; step < count; step += 1) first = periodKey(addDays(`${first}-01`, -1), 'month')
  return { from: `${first}-01`, to: periodBounds(thisMonth, 'month').to }
}

// The quick ranges, from today and the oldest entry's day (none yet: all time is this month).
export function presets(today: string, firstDay: string | null): Preset[] {
  const year = periodKey(today, 'year')
  const lastMonth = periodKey(addDays(`${periodKey(today, 'month')}-01`, -1), 'month')
  const thisMonth = periodBounds(periodKey(today, 'month'), 'month')
  return [
    { key: 'thisMonth', range: thisMonth },
    { key: 'lastMonth', range: periodBounds(lastMonth, 'month') },
    { key: 'last3', range: monthsBack(today, 3) },
    { key: 'last6', range: monthsBack(today, 6) },
    { key: 'last12', range: monthsBack(today, 12) },
    { key: 'thisYear', range: periodBounds(year, 'year') },
    { key: 'lastYear', range: periodBounds(String(Number(year) - 1), 'year') },
    { key: 'allTime', range: { from: firstDay ?? thisMonth.from, to: thisMonth.to } },
  ]
}

export function sameRange(first: DayRange, second: DayRange): boolean {
  return first.from === second.from && first.to === second.to
}

const LABEL_OPTIONS: Record<Grain, Intl.DateTimeFormatOptions> = {
  day: { day: 'numeric', timeZone: 'UTC' },
  month: { month: 'short', timeZone: 'UTC' },
  year: { year: 'numeric', timeZone: 'UTC' },
}

// A period as its bar or cell is labelled: "8", "Des", "2026".
export function periodLabel(key: string, grain: Grain, lang: Lang): string {
  return utc(periodBounds(key, grain).from).toLocaleDateString(LOCALES[lang], LABEL_OPTIONS[grain])
}

// A period in full, for the donut and the table: "8 Des 2026", "Desember 2026", "2026".
export function periodTitle(key: string, grain: Grain, lang: Lang): string {
  const options: Intl.DateTimeFormatOptions =
    grain === 'day'
      ? { day: 'numeric', month: 'short', year: 'numeric' }
      : grain === 'month'
        ? { month: 'long', year: 'numeric' }
        : { year: 'numeric' }
  return utc(periodBounds(key, grain).from).toLocaleDateString(LOCALES[lang], { ...options, timeZone: 'UTC' })
}

// A month's days as the calendar lays them out: whole weeks, Monday first, with the days
// of the months around it muted.
export function monthCells(month: string, lang: Lang): RangeCell[] {
  const bounds = periodBounds(month, 'month')
  const mondayOffset = (utc(bounds.from).getUTCDay() + 6) % 7
  const sundayOffset = 6 - ((utc(bounds.to).getUTCDay() + 6) % 7)
  const cells: RangeCell[] = []
  for (let day = addDays(bounds.from, -mondayOffset); day <= addDays(bounds.to, sundayOffset); day = addDays(day, 1)) {
    cells.push({
      key: day,
      label: periodLabel(day, 'day', lang),
      from: day,
      to: day,
      isMuted: day < bounds.from || day > bounds.to,
    })
  }
  return cells
}

export function yearMonthCells(year: string, lang: Lang): RangeCell[] {
  return periodsIn(periodBounds(year, 'year'), 'month').map((month) => ({
    key: month,
    label: periodLabel(month, 'month', lang),
    ...periodBounds(month, 'month'),
  }))
}

export function yearCells(lastYear: string, count: number): RangeCell[] {
  const first = String(Number(lastYear) - count + 1)
  return periodsIn({ from: `${first}-01-01`, to: `${lastYear}-12-31` }, 'year').map((year) => ({
    key: year,
    label: year,
    ...periodBounds(year, 'year'),
  }))
}

// Monday to Sunday in the person's language: narrow for the calendar's header ("M"),
// short under the weekday chart ("Sen"), long for screen readers ("Senin").
export function weekdayNames(lang: Lang, width: 'narrow' | 'short' | 'long' = 'narrow'): string[] {
  const monday = '2024-01-01' // a Monday
  return Array.from({ length: 7 }, (_, offset) =>
    utc(addDays(monday, offset)).toLocaleDateString(LOCALES[lang], { weekday: width, timeZone: 'UTC' }),
  )
}

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/

// A span kept in the page's address (?from=2026-10-01&to=2026-12-08&grain=day), so it
// survives a reload and can be shared; anything malformed is ignored.
export function rangeFromQuery(query: Record<string, unknown>): { range: DayRange; grain: Grain } | null {
  const { from, to, grain } = query
  if (typeof from !== 'string' || typeof to !== 'string' || !ISO_DAY.test(from) || !ISO_DAY.test(to)) return null
  const range = ordered(from, to)
  const picked = GRAINS.find((each) => each === grain) ?? fittingGrain(range)
  return { range, grain: isTooFine(range, picked) ? 'month' : picked }
}

export function rangeToQuery(range: DayRange, grain: Grain): Record<string, string> {
  return { from: range.from, to: range.to, grain }
}

// The span Wawasan's chart moves to when its Hari/Bulan/Tahun switch is used, so the bars
// read at that grain: by day, the span if it's two months or less, else this month; by
// month, the span if it's a year to three years, else the last 12 months (so a short span
// still shows every month, empty ones too); by year, the span
// if it already covers more than one calendar year, else everything since the first entry.
export function rangeForGrain(range: DayRange, grain: Grain, today: string, firstDay: string | null): DayRange {
  const quick = (key: PresetKey): DayRange => presets(today, firstDay).find((preset) => preset.key === key)!.range
  const days = daysIn(range)
  if (grain === 'day') return days <= DAYS_FOR_DAY_BARS ? range : quick('thisMonth')
  if (grain === 'month') {
    const isYearOrMore = periodsIn(range, 'month').length >= MONTHS_IN_YEAR
    return isYearOrMore && days <= DAYS_FOR_MONTH_BARS ? range : quick('last12')
  }
  return periodsIn(range, 'year').length > 1 ? range : quick('allTime')
}
