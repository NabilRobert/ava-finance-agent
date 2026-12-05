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
