// Money by category, for the donuts and legends: the biggest categories first, anything
// past the slices as "Lainnya". Each slice also knows where its arc starts, as a share of
// the whole circle, and its category's own colour from the design.

import type { Component } from 'vue'
import { Bike, Coins, Heart, Receipt, ShoppingBag, Tag, Ticket, Utensils, Wallet } from 'lucide-vue-next'
import type { CategoryTotal, Entry } from './types'

export const UNCATEGORISED = 'Lainnya' // Ava's own name for it (D31)
const MAX_SLICES = 8 // Ava's spending categories all fit; more would fold into Lainnya

// The categories an entry can be in, in Ava's order (src/ava/parsing/keywords.py).
export const SPENDING_CATEGORIES = ['Makan', 'Transport', 'Belanja', 'Tagihan', 'Hiburan', 'Kesehatan', 'Lainnya']
export const INCOME_CATEGORIES = ['Gaji', 'Pemasukan Lain']

// Each category's look, the same on every page and in every theme (component sheet: Warna
// kategori): its swatch (donut, bars, the small square), a tint behind ink of the same
// family (chips, the round icon), the colour that reads on the swatch (the picker's chosen
// icon), and its icon. The colours are theme tokens
// (theme-<name>.css), so a theme changes them without touching this.
export interface CategoryLook {
  swatch: string
  tint: string
  ink: string
  onSwatch: string
  icon: Component
}

const LOOKS: Record<string, CategoryLook> = {
  Makan: {
    swatch: 'var(--gold)',
    tint: 'var(--cat-gold-tint)',
    ink: 'var(--cat-gold-ink)',
    onSwatch: 'var(--on-gold)',
    icon: Utensils,
  },
  Transport: {
    swatch: 'var(--color-teal)',
    tint: 'var(--cat-teal-tint)',
    ink: 'var(--cat-teal-ink)',
    onSwatch: 'var(--ink)',
    icon: Bike,
  },
  Belanja: {
    swatch: 'var(--color-plum)',
    tint: 'var(--cat-red-tint)',
    ink: 'var(--cat-red-ink)',
    onSwatch: 'var(--on-accent)',
    icon: ShoppingBag,
  },
  Tagihan: {
    swatch: 'var(--chart-brand)',
    tint: 'var(--cat-blue-tint)',
    ink: 'var(--cat-blue-ink)',
    onSwatch: 'var(--on-brand)',
    icon: Receipt,
  },
  Hiburan: {
    swatch: 'var(--color-blush)',
    tint: 'var(--cat-pink-tint)',
    ink: 'var(--cat-pink-ink)',
    onSwatch: 'var(--ink)',
    icon: Ticket,
  },
  Kesehatan: {
    swatch: 'var(--color-mint)',
    tint: 'var(--cat-mint-tint)',
    ink: 'var(--cat-mint-ink)',
    onSwatch: 'var(--ink)',
    icon: Heart,
  },
  Gaji: {
    swatch: 'var(--color-teal)',
    tint: 'var(--cat-teal-tint)',
    ink: 'var(--cat-teal-ink)',
    onSwatch: 'var(--ink)',
    icon: Wallet,
  },
  'Pemasukan Lain': {
    swatch: 'var(--color-mint)',
    tint: 'var(--cat-mint-tint)',
    ink: 'var(--cat-mint-ink)',
    onSwatch: 'var(--ink)',
    icon: Coins,
  },
  Lainnya: { swatch: 'var(--other)', tint: 'var(--sunk)', ink: 'var(--muted)', onSwatch: 'var(--ink)', icon: Tag },
}

export function lookOf(category: string | null): CategoryLook {
  return LOOKS[category ?? UNCATEGORISED] ?? LOOKS.Lainnya!
}

export function colorOf(category: string | null): string {
  return lookOf(category).swatch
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
// colors: for labels that aren't categories (Wawasan's "Keduanya": income against spending).
export function slicesOf(
  totals: Map<string, number>,
  hidden: Set<string> = new Set(),
  maxSlices = MAX_SLICES,
  colors: Record<string, string> = {},
): Slice[] {
  const shown = new Map([...totals].filter(([label]) => !hidden.has(label)))
  const [kept, rest] = keptAndRest(shown, maxSlices)
  const slices: [string, number][] = rest > 0 ? [...kept, [UNCATEGORISED, rest]] : kept
  const whole = slices.reduce((sum, [, total]) => sum + total, 0)
  let startsAt = 0
  return slices.map(([label, total]) => {
    const share = whole ? total / whole : 0
    const slice = { label, total, share, startsAt, color: colors[label] ?? colorOf(label) }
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
