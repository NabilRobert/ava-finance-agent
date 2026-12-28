// Dates as the pages say them, in the interface language: "Jumat, 5 Desember 2026".

import { wholePeriodOf } from './dateRange'
import { LOCALES, type Lang } from './preferences'

const MORNING_ENDS = 11 // the hours Indonesians greet with pagi, siang, sore and malam
const MIDDAY_ENDS = 15
const AFTERNOON_ENDS = 18

export function longDate(lang: Lang, today: Date = new Date()): string {
  const format = { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' } as const
  return new Intl.DateTimeFormat(LOCALES[lang], format).format(today)
}

// "1 April 2027", "2027年4月1日": one day in full, read as UTC so it never shifts.
export function fullDate(lang: Lang, isoDate: string): string {
  const [year = 0, month = 1, day = 1] = isoDate.split('-').map(Number)
  const format = { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' } as const
  return new Intl.DateTimeFormat(LOCALES[lang], format).format(new Date(Date.UTC(year, month - 1, day)))
}

// "Senin, 7 Desember": a day's heading in a list grouped by day (boards Main, Desktop). A list
// that reaches past this year (the Logs page) asks for the year too: "Senin, 7 Desember 2025".
export function dayHeading(lang: Lang, isoDate: string, withYear = false): string {
  const [year = 0, month = 1, day = 1] = isoDate.split('-').map(Number)
  const format = { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' } as const
  const shown = withYear ? { ...format, year: 'numeric' as const } : format
  return new Intl.DateTimeFormat(LOCALES[lang], shown).format(new Date(Date.UTC(year, month - 1, day)))
}

export interface HeadedItem<T> {
  item: T
  heading: string // the day's heading before the first item of each day, else ''
}

// A list grouped by day, as Catatan and the Logs page show it: each item, with its day's
// heading on the first item of that day. The items come in their order, newest first or not.
export function withDayHeadings<T>(
  items: readonly T[],
  dayOf: (item: T) => string,
  headingOf: (isoDate: string) => string,
): HeadedItem<T>[] {
  const headed: HeadedItem<T>[] = []
  let previousDay = ''
  for (const item of items) {
    const day = dayOf(item)
    headed.push({ item, heading: day === previousDay ? '' : headingOf(day) })
    previousDay = day
  }
  return headed
}

export function monthLabel(lang: Lang, yearMonth: string): string {
  const [year = 0, month = 1] = yearMonth.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, 1))
  return new Intl.DateTimeFormat(LOCALES[lang], { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(date)
}

export function monthName(lang: Lang, yearMonth: string): string {
  const [year = 0, month = 1] = yearMonth.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, 1))
  return new Intl.DateTimeFormat(LOCALES[lang], { month: 'long', timeZone: 'UTC' }).format(date)
}

// "Des 2026", "Dec 2026", "2026年12月": a month in short, in each language's own order.
export function shortMonthYear(lang: Lang, yearMonth: string): string {
  const [year = 0, month = 1] = yearMonth.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, 1))
  return new Intl.DateTimeFormat(LOCALES[lang], { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(date)
}

export function shortMonth(lang: Lang, yearMonth: string): string {
  const [year = 0, month = 1] = yearMonth.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, 1))
  return new Intl.DateTimeFormat(LOCALES[lang], { month: 'short', timeZone: 'UTC' }).format(date)
}

// Which greeting fits the hour: the message key under "home.greeting".
export function greetingKey(today: Date = new Date()): 'morning' | 'midday' | 'afternoon' | 'evening' {
  const hour = today.getHours()
  if (hour < MORNING_ENDS) return 'morning'
  if (hour < MIDDAY_ENDS) return 'midday'
  if (hour < AFTERNOON_ENDS) return 'afternoon'
  return 'evening'
}

// A date range as the design writes it: "1–5 Desember 2026", "1 Okt – 5 Des 2026" across
// months, or "1 Okt 2025 – 5 Des 2026" across years. Dates are read as UTC, so a day never
// shifts.
export function rangeLabel(lang: Lang, dateFrom: string, dateTo: string): string {
  const [fromMonth, toMonth] = [dateFrom.slice(0, 7), dateTo.slice(0, 7)]
  const [fromDay, toDay] = [Number(dateFrom.slice(8, 10)), Number(dateTo.slice(8, 10))]
  const year = dateTo.slice(0, 4)
  // A whole calendar year or month goes by its name: "2026", not "1 Jan – 31 Des 2026".
  const whole = wholePeriodOf({ from: dateFrom, to: dateTo })
  if (whole) return whole.grain === 'year' ? yearLabel(lang, whole.key) : monthLabel(lang, whole.key)
  if (lang === 'ja') return japaneseRange(dateFrom, dateTo)
  if (fromMonth === toMonth) return `${fromDay}–${toDay} ${monthName(lang, toMonth)} ${year}`
  if (dateFrom.slice(0, 4) !== year) {
    return `${fromDay} ${shortMonth(lang, fromMonth)} ${dateFrom.slice(0, 4)} – ${toDay} ${shortMonth(lang, toMonth)} ${year}`
  }
  return `${fromDay} ${shortMonth(lang, fromMonth)} – ${toDay} ${shortMonth(lang, toMonth)} ${year}`
}

// "2026", or "2026年" in Japanese.
function yearLabel(lang: Lang, year: string): string {
  const date = new Date(Date.UTC(Number(year), 0, 1))
  return new Intl.DateTimeFormat(LOCALES[lang], { year: 'numeric', timeZone: 'UTC' }).format(date)
}

// Japanese writes the year first and joins with a wave dash: "2026年12月1日～5日", or
// "2026年10月1日～12月5日" across months. Intl's own formatRange gives "2026/12/01～…" here.
function japaneseRange(dateFrom: string, dateTo: string): string {
  const [fromYear, fromMonth, fromDay] = dateFrom.split('-').map(Number)
  const [, toMonth, toDay] = dateTo.split('-').map(Number)
  const [toYear] = dateTo.split('-').map(Number)
  if (toYear !== fromYear) return `${fromYear}年${fromMonth}月${fromDay}日～${toYear}年${toMonth}月${toDay}日`
  const end = fromMonth === toMonth ? `${toDay}日` : `${toMonth}月${toDay}日`
  return `${fromYear}年${fromMonth}月${fromDay}日～${end}`
}

// "Okt–Des": the months a period spans, for the month card's label.
export function monthSpan(lang: Lang, firstMonth: string, lastMonth: string): string {
  return `${shortMonth(lang, firstMonth)}–${shortMonth(lang, lastMonth)}`
}

export type Ago = { unit: 'now' | 'minutes' | 'hours' | 'yesterday' } | { unit: 'date'; date: string }

const MINUTE_MS = 60_000
const HOUR_MS = 60 * MINUTE_MS
const DAY_MS = 24 * HOUR_MS

// How long ago something happened, as the admin queue says it: "10 mnt lalu", "2 jam
// lalu", "kemarin", or the date. Returns the unit and its number; the page words it.
export function timeAgo(lang: Lang, iso: string, now: Date = new Date()): Ago & { n: number } {
  const elapsed = now.getTime() - new Date(iso).getTime()
  if (elapsed < MINUTE_MS) return { unit: 'now', n: 0 }
  if (elapsed < HOUR_MS) return { unit: 'minutes', n: Math.floor(elapsed / MINUTE_MS) }
  if (elapsed < DAY_MS) return { unit: 'hours', n: Math.floor(elapsed / HOUR_MS) }
  if (elapsed < 2 * DAY_MS) return { unit: 'yesterday', n: 1 }
  const date = new Intl.DateTimeFormat(LOCALES[lang], { day: 'numeric', month: 'short' }).format(new Date(iso))
  return { unit: 'date', date, n: 0 }
}

// A weekday's name in the interface language: 6 → "Sabtu" / "Saturday".
export function weekdayName(lang: Lang, weekday: number): string {
  const aSunday = new Date(Date.UTC(2026, 0, 4 + weekday)) // 4 Jan 2026 was a Sunday
  return new Intl.DateTimeFormat(LOCALES[lang], { weekday: 'long', timeZone: 'UTC' }).format(aSunday)
}
