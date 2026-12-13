// Catatan's column filters: which entries the Category and Receipt column headers let
// through. Each column keeps the values ticked in its header; an empty list lets every entry
// through, so "no filter" and "nothing ticked" are the same. Filtering happens on the rows
// already loaded, like the category menu it replaces.
import { INCOME_CATEGORIES, SPENDING_CATEGORIES, UNCATEGORISED, colorOf } from '@/lib/categories'
import type { Option } from '@/lib/options'
import type { Entry } from '@/lib/types'

export type ReceiptChoice = 'with' | 'without'
export const RECEIPT_CHOICES: readonly ReceiptChoice[] = ['with', 'without']

export interface ColumnFilters {
  categories: string[]
  receipts: ReceiptChoice[]
}

export interface ColumnOption<V extends string> extends Option<V> {
  color?: string // a category's colour square
}

export interface ColumnOptions {
  categories: ColumnOption<string>[]
  receipts: ColumnOption<ReceiptChoice>[]
}

export const NO_FILTERS: ColumnFilters = { categories: [], receipts: [] }

// Ava's own order: spending, then income; anything else after, A to Z.
const KNOWN_ORDER = [...SPENDING_CATEGORIES, ...INCOME_CATEGORIES]

export function isFiltering(filters: ColumnFilters): boolean {
  return filters.categories.length > 0 || filters.receipts.length > 0
}

export function categoryOfEntry(entry: Entry): string {
  return entry.category ?? UNCATEGORISED
}

function receiptOf(entry: Entry): ReceiptChoice {
  return entry.receipts?.length ? 'with' : 'without'
}

export function passes(entry: Entry, filters: ColumnFilters): boolean {
  const isCategoryShown = !filters.categories.length || filters.categories.includes(categoryOfEntry(entry))
  const isReceiptShown = !filters.receipts.length || filters.receipts.includes(receiptOf(entry))
  return isCategoryShown && isReceiptShown
}

function byKnownOrder(first: string, second: string): number {
  const firstAt = KNOWN_ORDER.indexOf(first)
  const secondAt = KNOWN_ORDER.indexOf(second)
  if (firstAt === -1 && secondAt === -1) return first.localeCompare(second)
  if (firstAt === -1) return 1
  if (secondAt === -1) return -1
  return firstAt - secondAt
}

// The categories the loaded entries use, plus any still ticked, so a tick can always be
// taken off even after the span changes.
export function categoryOptions(entries: Entry[], ticked: string[]): ColumnOption<string>[] {
  const used = new Set([...entries.map(categoryOfEntry), ...ticked])
  return [...used].sort(byKnownOrder).map((value) => ({ value, label: value, color: colorOf(value) }))
}
