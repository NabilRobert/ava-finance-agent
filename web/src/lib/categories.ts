// Money by category, for the donuts and legends: the biggest categories first, anything
// past the slices as "Lainnya". Each slice also knows where its arc starts, as a share of
// the whole circle, and its category's own colour from the design.

import type { CategoryTotal, Entry } from './types'

const UNCATEGORISED = 'Lainnya' // Ava's own name for it (D31)
const MAX_SLICES = 8 // Ava's spending categories all fit; more would fold into Lainnya

// The categories an entry can be in, in Ava's order (src/ava/parsing/keywords.py).
export const SPENDING_CATEGORIES = ['Makan', 'Transport', 'Belanja', 'Tagihan', 'Hiburan', 'Kesehatan', 'Lainnya']
export const INCOME_CATEGORIES = ['Gaji', 'Pemasukan Lain']

// One colour per category, the same on every page (style.css tokens).
const CATEGORY_COLORS: Record<string, string> = {
  Makan: 'var(--chart)',
  Transport: 'var(--color-teal)',
  Belanja: 'var(--color-plum)',
  Tagihan: 'var(--color-blush)',
  Hiburan: 'var(--color-mint)',
  Kesehatan: 'var(--muted)',
  Gaji: 'var(--color-teal)',
  'Pemasukan Lain': 'var(--color-mint)',
  Lainnya: 'var(--other)',
}

export function colorOf(category: string | null): string {
  return CATEGORY_COLORS[category ?? UNCATEGORISED] ?? CATEGORY_COLORS.Lainnya ?? ''
}

export interface Slice {
  label: string
  total: number
  share: number // 0..1 of the whole
  startsAt: number // 0..1: where this slice's arc begins
  color: string
}

// One currency's totals: rupiah and yen are never added together (D39).
export function totalsByCategory(
  entries: Entry[],
  direction: Entry['direction'] = 'spending',
  currency = 'IDR',
): Map<string, number> {
  const totals = new Map<string, number>()
  for (const entry of entries) {
    if (entry.direction !== direction || entry.currency !== currency) continue
    const label = entry.category ?? UNCATEGORISED
    totals.set(label, (totals.get(label) ?? 0) + entry.amount_minor)
  }
  return totals
}

// The same from totals Yosan already summed (GET /api/entries/totals).
export function categoryTotals(
  rows: CategoryTotal[],
  direction: Entry['direction'],
  currency = 'IDR',
): Map<string, number> {
  const totals = new Map<string, number>()
  for (const row of rows) {
    if (row.direction !== direction || row.currency !== currency) continue
    const label = row.category ?? UNCATEGORISED
    totals.set(label, (totals.get(label) ?? 0) + row.total_minor)
  }
  return totals
}

// Named categories, biggest first, and what goes in Lainnya: uncategorised money, plus
// the smallest categories when there are more than the slices can show.
function keptAndRest(totals: Map<string, number>, maxSlices: number): [[string, number][], number] {
  const uncategorised = totals.get(UNCATEGORISED) ?? 0
  const named = [...totals].filter(([label]) => label !== UNCATEGORISED).sort((a, b) => b[1] - a[1])
  const fits = named.length + (uncategorised ? 1 : 0) <= maxSlices
  const kept = fits ? named : named.slice(0, maxSlices - 1)
  const dropped = fits ? [] : named.slice(maxSlices - 1)
  return [kept, uncategorised + dropped.reduce((sum, [, total]) => sum + total, 0)]
}

// Slices from category totals; hidden categories are left out, so the rest fill the circle.
export function slicesOf(
  totals: Map<string, number>,
  hidden: Set<string> = new Set(),
  maxSlices = MAX_SLICES,
): Slice[] {
  const shown = new Map([...totals].filter(([label]) => !hidden.has(label)))
  const [kept, rest] = keptAndRest(shown, maxSlices)
  const slices: [string, number][] = rest > 0 ? [...kept, [UNCATEGORISED, rest]] : kept
  const whole = slices.reduce((sum, [, total]) => sum + total, 0)
  let startsAt = 0
  return slices.map(([label, total]) => {
    const share = whole ? total / whole : 0
    const slice = { label, total, share, startsAt, color: colorOf(label) }
    startsAt += share
    return slice
  })
}

// The hidden set with this category switched: a shown one is hidden, a hidden one shown.
export function toggled(hidden: Set<string>, label: string): Set<string> {
  const next = new Set(hidden)
  if (next.has(label)) next.delete(label)
  else next.add(label)
  return next
}

export function categoriesFor(direction: Entry['direction']): string[] {
  return direction === 'income' ? INCOME_CATEGORIES : SPENDING_CATEGORIES
}
