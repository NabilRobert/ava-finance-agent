// Catatan's column controls: which entries the Category, Receipt and Amount headers let
// through, and the order the Date and Amount headers put them in (one order at a time). A checklist column keeps the values
// ticked in its header; an empty list lets every entry through, so "no filter" and "nothing
// ticked" are the same. An amount range is in the currency shown on the Rp / ¥ switch, so
// entries in the other currency fall outside it: they can't be compared without a rate
// (D39). Everything works on the rows already loaded.
import { UNCATEGORISED, categoriesFor, colorOf } from '@/lib/categories'
import type { Option } from '@/lib/options'
import type { Entry } from '@/lib/types'

export type ReceiptChoice = 'with' | 'without'
export const RECEIPT_CHOICES: readonly ReceiptChoice[] = ['with', 'without']

export type RowOrder = 'newest' | 'oldest' | 'biggest' | 'smallest'
export const DATE_ORDERS: readonly RowOrder[] = ['newest', 'oldest'] // the Date header's
export const AMOUNT_ORDERS: readonly RowOrder[] = ['biggest', 'smallest'] // the Amount header's

export interface AmountRange {
  min: number | null // minor units, in the shown currency; null for no bound
  max: number | null
}

export interface ColumnFilters {
  categories: string[]
  receipts: ReceiptChoice[]
  amount: AmountRange
  order: RowOrder // how the rows are ordered; not a filter
}

export interface ColumnOption<V extends string> extends Option<V> {
  color?: string // a category's colour square
}

export interface ColumnOptions {
  categories: ColumnOption<string>[]
  receipts: ColumnOption<ReceiptChoice>[]
  currency: string // the one the amount range is typed in
}

export const NO_FILTERS: ColumnFilters = {
  categories: [],
  receipts: [],
  amount: { min: null, max: null },
  order: 'newest',
}

// Yosan's own order (the built-ins and the owner's own, D60): spending, then income;
// anything else after, A to Z.
function knownOrder(): string[] {
  return [...categoriesFor('spending'), ...categoriesFor('income')]
}

export function hasRange(range: AmountRange): boolean {
  return range.min !== null || range.max !== null
}

export function isFiltering(filters: ColumnFilters): boolean {
  return filters.categories.length > 0 || filters.receipts.length > 0 || hasRange(filters.amount)
}

export function categoryOfEntry(entry: Entry): string {
  return entry.category ?? UNCATEGORISED
}

function receiptOf(entry: Entry): ReceiptChoice {
  return entry.receipts?.length ? 'with' : 'without'
}

function isInRange(entry: Entry, range: AmountRange, currency: string): boolean {
  if (!hasRange(range)) return true
  if (entry.currency !== currency) return false
  const isAboveMin = range.min === null || entry.amount_minor >= range.min
  const isBelowMax = range.max === null || entry.amount_minor <= range.max
  return isAboveMin && isBelowMax
}

export function passes(entry: Entry, filters: ColumnFilters, currency: string): boolean {
  const isCategoryShown = !filters.categories.length || filters.categories.includes(categoryOfEntry(entry))
  const isReceiptShown = !filters.receipts.length || filters.receipts.includes(receiptOf(entry))
  return isCategoryShown && isReceiptShown && isInRange(entry, filters.amount, currency)
}

// Biggest or smallest first, the shown currency's entries before the other's (amounts in
// two currencies don't compare). The server sends the newest first, so oldest first is
// that order turned round.
export function inOrder(entries: Entry[], order: RowOrder, currency: string): Entry[] {
  if (order === 'newest') return entries
  if (order === 'oldest') return [...entries].reverse()
  const direction = order === 'biggest' ? -1 : 1
  return [...entries].sort((first, second) => {
    const currencyFirst = Number(first.currency !== currency) - Number(second.currency !== currency)
    return currencyFirst || direction * (first.amount_minor - second.amount_minor)
  })
}

function byKnownOrder(order: string[], first: string, second: string): number {
  const firstAt = order.indexOf(first)
  const secondAt = order.indexOf(second)
  if (firstAt === -1 && secondAt === -1) return first.localeCompare(second)
  if (firstAt === -1) return 1
  if (secondAt === -1) return -1
  return firstAt - secondAt
}

// The categories the loaded entries use, plus any still ticked, so a tick can always be
// taken off even after the span changes.
export function categoryOptions(entries: Entry[], ticked: string[]): ColumnOption<string>[] {
  const used = new Set([...entries.map(categoryOfEntry), ...ticked])
  const order = knownOrder()
  return [...used]
    .sort((first, second) => byKnownOrder(order, first, second))
    .map((value) => ({ value, label: value, color: colorOf(value) }))
}
