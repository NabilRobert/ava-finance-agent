// Months as the pages use them: "2026-12", and the first and last day of one.
import { LOCALES, type Lang } from './preferences'
import type { Entry } from './types'

export function currentMonth(today: Date = new Date()): string {
  return today.toISOString().slice(0, 7)
}

export function lastDayOf(yearMonth: string): string {
  const [year = 0, monthNumber = 1] = yearMonth.split('-').map(Number)
  return new Date(Date.UTC(year, monthNumber, 0)).toISOString().slice(0, 10)
}

// The entry filters for one month, or no date filter for ''.
export function monthRange(yearMonth: string): { date_from: string | null; date_to: string | null } {
  if (!yearMonth) return { date_from: null, date_to: null }
  return { date_from: `${yearMonth}-01`, date_to: lastDayOf(yearMonth) }
}

// "2026-12-05" → "5 Des", "5 Dec" or "12月5日", for lists where a full date takes too much
// room. The date is read as UTC, so it never shifts a day in the reader's time zone.
export function shortDate(isoDate: string, lang: Lang = 'en'): string {
  const format = new Intl.DateTimeFormat(LOCALES[lang], { day: 'numeric', month: 'short', timeZone: 'UTC' })
  return format.format(new Date(`${isoDate}T00:00:00Z`))
}

// "2026-12-05" → "05/12/26": a phone's narrow date, written the same in every language.
export function numericDate(isoDate: string): string {
  const [year = '', month = '', day = ''] = isoDate.slice(0, 10).split('-')
  return `${day}/${month}/${year.slice(2)}`
}

// "2026-12-08": a moment's day on this device's clock (toISOString would give UTC's day,
// which is yesterday in Jakarta before 07:00).
export function localIsoDate(moment: Date = new Date()): string {
  const month = String(moment.getMonth() + 1).padStart(2, '0')
  return `${moment.getFullYear()}-${month}-${String(moment.getDate()).padStart(2, '0')}`
}

// "07:05": a moment's hours and minutes on this device's clock, as a time input takes them.
export function localClock(moment: Date = new Date()): string {
  return `${String(moment.getHours()).padStart(2, '0')}:${String(moment.getMinutes()).padStart(2, '0')}`
}

// "14:32": a moment's time on this device's clock.
export function clockTime(iso: string, lang: Lang = 'en'): string {
  return new Intl.DateTimeFormat(LOCALES[lang], { hour: '2-digit', minute: '2-digit' }).format(new Date(iso))
}

// "6 Des, 14:32": a moment's day and time on this device's clock.
export function dayAndTime(iso: string, lang: Lang = 'en'): string {
  const format = new Intl.DateTimeFormat(LOCALES[lang], { day: 'numeric', month: 'short' })
  return `${format.format(new Date(iso))}, ${clockTime(iso, lang)}`
}

// An entry's date in a list, with its time: "6 Des, 19:30". An entry from before entries
// had a time shows the time it was saved, when that was the same day; saved another day
// (written in later), or before times were kept, it shows the date alone, so a time never
// sits beside the wrong day. isNumeric: the phone's ledger writes the day as "05/12/26".
export function entryWhen(
  entry: Pick<Entry, 'occurred_on' | 'occurred_time' | 'saved_at'>,
  lang: Lang = 'en',
  isNumeric = false,
): string {
  const day = isNumeric ? numericDate(entry.occurred_on) : shortDate(entry.occurred_on, lang)
  if (entry.occurred_time) return `${day}, ${entry.occurred_time}` // already on the person's clock
  if (!entry.saved_at) return day
  const savedDay = localIsoDate(new Date(entry.saved_at))
  return savedDay === entry.occurred_on ? `${day}, ${clockTime(entry.saved_at, lang)}` : day
}

// "2026-01" and -2 → "2025-11".
export function addMonths(yearMonth: string, delta: number): string {
  const [year = 0, month = 1] = yearMonth.split('-').map(Number)
  const index = year * 12 + (month - 1) + delta
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, '0')}`
}

export interface DateRange {
  date_from: string
  date_to: string
}

export type Period = 'month' | 'last' | 'quarter'

// Home's periods: this month so far, last month, or the last three months up to today.
export function periodRange(period: Period, today: Date = new Date()): DateRange {
  const now = currentMonth(today)
  const day = today.toISOString().slice(0, 10)
  if (period === 'last') return { date_from: `${addMonths(now, -1)}-01`, date_to: lastDayOf(addMonths(now, -1)) }
  if (period === 'quarter') return { date_from: `${addMonths(now, -2)}-01`, date_to: day }
  return { date_from: `${now}-01`, date_to: day }
}

// The same days of last month: 1–5 November when today is 5 December (fewer days in
// a shorter month), so a month so far compares with like for like.
export function sameDaysLastMonth(today: Date = new Date()): DateRange {
  const previous = addMonths(currentMonth(today), -1)
  const lastDay = lastDayOf(previous)
  const day = Math.min(today.getUTCDate(), Number(lastDay.slice(8, 10)))
  return { date_from: `${previous}-01`, date_to: `${previous}-${String(day).padStart(2, '0')}` }
}

// The last `count` months, newest first: "2026-12", "2026-11", …
export function recentMonths(count: number, today: Date = new Date()): string[] {
  const now = currentMonth(today)
  return Array.from({ length: count }, (_, index) => addMonths(now, -index))
}
