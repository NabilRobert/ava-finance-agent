// Dates as the pages say them, in the interface language: "Jumat, 5 Desember 2026".

import type { Lang } from './preferences'

const LOCALES: Record<Lang, string> = { id: 'id-ID', en: 'en-GB' }
const MORNING_ENDS = 11 // the hours Indonesians greet with pagi, siang, sore and malam
const MIDDAY_ENDS = 15
const AFTERNOON_ENDS = 18

export function longDate(lang: Lang, today: Date = new Date()): string {
  const format = { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' } as const
  return new Intl.DateTimeFormat(LOCALES[lang], format).format(today)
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

// A date range as the design writes it: "1–5 Desember 2026", or "1 Okt – 5 Des 2026"
// across months. Dates are read as UTC, so a day never shifts.
export function rangeLabel(lang: Lang, dateFrom: string, dateTo: string): string {
  const [fromMonth, toMonth] = [dateFrom.slice(0, 7), dateTo.slice(0, 7)]
  const [fromDay, toDay] = [Number(dateFrom.slice(8, 10)), Number(dateTo.slice(8, 10))]
  const year = dateTo.slice(0, 4)
  if (fromMonth === toMonth) return `${fromDay}–${toDay} ${monthName(lang, toMonth)} ${year}`
  return `${fromDay} ${shortMonth(lang, fromMonth)} – ${toDay} ${shortMonth(lang, toMonth)} ${year}`
}

// "Okt–Des": the months a period spans, for the month card's label.
export function monthSpan(lang: Lang, firstMonth: string, lastMonth: string): string {
  return `${shortMonth(lang, firstMonth)}–${shortMonth(lang, lastMonth)}`
}
