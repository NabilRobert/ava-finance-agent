// Months as the pages use them: "2026-12", and the first and last day of one.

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

// "2026-12-05" → "5 Des" or "5 Dec", for lists where a full date takes too much room.
// The date is read as UTC, so it never shifts a day in the reader's time zone.
const SHORT_LOCALES = { id: 'id-ID', en: 'en-GB' } as const

export function shortDate(isoDate: string, lang: 'id' | 'en' = 'en'): string {
  const format = new Intl.DateTimeFormat(SHORT_LOCALES[lang], { day: 'numeric', month: 'short', timeZone: 'UTC' })
  return format.format(new Date(`${isoDate}T00:00:00Z`))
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
