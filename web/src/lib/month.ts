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
