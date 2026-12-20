// Which lines of Yosan's answer are figures, and how a day in them reads.
//
// The model writes entries as "- Fore | 3 Dec | Rp38.000" (Yosan's server fills them in for
// [[entries]], src/ava/ask/answer_tables.py) and totals as "- Makan: Rp185.000". A list whose
// lines are all like that becomes a table on the Ask page. The same rules as the Telegram
// bot's src/bot/figures.py, so an answer reads the same way in both.

import { numericDate } from './month'
import { LOCALES, type Lang } from './preferences'

const AMOUNT_CELL = /^[-+]?(?:Rp|¥)?\s?\d[\d.,]*$/
// "Makan: Rp185.000", "Fore, 3 Dec - Rp38.000", "Ramen ¥900".
const AMOUNT_LINE = /^(?<label>.+?)\s*[:–—-]?\s+(?<amount>[-+]?(?:Rp|¥)\s?\d[\d.,]*)$/
const NAME_DAY_AMOUNT = 3 // cells in an entry's row; a total's row has two
// A day as Yosan's entries table writes it: "3 Dec", or "3 Dec 2025" in another year.
const TABLE_DAY = /^(?<day>\d{1,2}) (?<month>[A-Z][a-z]{2})(?: (?<year>\d{4}))?$/
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

// A list line's cells (name, maybe a day, then the amount), or null if it isn't figures.
export function figureRow(line: string): string[] | null {
  const cells = line.split('|').map((cell) => cell.trim())
  const isPiped = cells.length >= 2 && cells.length <= NAME_DAY_AMOUNT && cells.every(Boolean)
  const amount = cells[cells.length - 1] ?? ''
  if (isPiped && AMOUNT_CELL.test(amount)) return [...cells.slice(0, -1), amount.replace(/\s/g, '')]
  const match = AMOUNT_LINE.exec(line)
  if (!match?.groups) return null
  return [match.groups.label ?? '', (match.groups.amount ?? '').replace(/\s/g, '')]
}

export function hasDays(rows: string[][]): boolean {
  return rows.some((row) => row.length === NAME_DAY_AMOUNT)
}

// Every row with the same columns: a row without a day gets an empty one before its amount.
export function withSameColumns(rows: string[][]): string[][] {
  const columns = Math.max(...rows.map((row) => row.length))
  return rows.map((row) => [...row.slice(0, -1), ...Array<string>(columns - row.length).fill(''), ...row.slice(-1)])
}

// Which columns hold amounts, so they can line up on the right.
export function amountColumns(rows: string[][]): boolean[] {
  return (rows[0] ?? []).map((_, column) => rows.every((row) => AMOUNT_CELL.test(row[column] ?? '')))
}

// How a table writes its days: in the page's language, or numerically on a phone.
export interface DayStyle {
  lang: Lang
  isNumeric: boolean
}

// "3 Dec" from Yosan's table as the page's language writes a day: "3 Des", "12月3日",
// with the year when Yosan gave one (a day in another year); or "03/12/26" on a phone,
// in every language. Anything else stays as written.
export function localDay(cell: string, style: DayStyle, today: Date = new Date()): string {
  const day = tableDay(cell, today)
  if (!day) return cell
  if (style.isNumeric) return numericDate(day.isoDate)
  const format = { day: 'numeric', month: 'short', timeZone: 'UTC' } as const
  const withYear = day.hasYear ? { ...format, year: 'numeric' as const } : format
  return new Intl.DateTimeFormat(LOCALES[style.lang], withYear).format(new Date(`${day.isoDate}T00:00:00Z`))
}

// "3 Dec 2025" → "2025-12-03"; a day without a year is this year's. Null if it isn't a day.
function tableDay(cell: string, today: Date): { isoDate: string; hasYear: boolean } | null {
  const groups = TABLE_DAY.exec(cell)?.groups
  const month = MONTHS.indexOf(groups?.month ?? '')
  if (!groups || month < 0) return null
  const year = groups.year ?? String(today.getFullYear())
  const isoDate = `${year}-${String(month + 1).padStart(2, '0')}-${(groups.day ?? '').padStart(2, '0')}`
  return { isoDate, hasYear: groups.year !== undefined }
}
