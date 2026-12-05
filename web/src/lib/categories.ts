// Spending by category, for the donut: the biggest few categories, the rest as "Other".
// Each slice also knows where its arc starts, as a share of the whole circle.

import type { Entry } from './types'

// The palette's five chart colours (style.css), one per slice.
export const SLICE_COLORS = ['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)', 'var(--chart-5)']
const UNCATEGORISED = 'Lainnya' // Ava's own name for it (D31)

export interface Slice {
  label: string
  total: number
  share: number // 0..1 of all spending
  startsAt: number // 0..1: where this slice's arc begins
  color: string
}

function totalsByCategory(entries: Entry[]): Map<string, number> {
  const totals = new Map<string, number>()
  for (const entry of entries) {
    if (entry.direction !== 'spending' || entry.currency !== 'IDR') continue
    const label = entry.category ?? UNCATEGORISED
    totals.set(label, (totals.get(label) ?? 0) + entry.amount_minor)
  }
  return totals
}

// Named categories, biggest first, and what goes in "Other": uncategorised spending, plus
// the smallest categories when there are more than the slices can show.
function keptAndRest(totals: Map<string, number>, maxSlices: number): [[string, number][], number] {
  const uncategorised = totals.get(UNCATEGORISED) ?? 0
  const named = [...totals].filter(([label]) => label !== UNCATEGORISED).sort((a, b) => b[1] - a[1])
  const fits = named.length + (uncategorised ? 1 : 0) <= maxSlices
  const kept = fits ? named : named.slice(0, maxSlices - 1)
  const dropped = fits ? [] : named.slice(maxSlices - 1)
  return [kept, uncategorised + dropped.reduce((sum, [, total]) => sum + total, 0)]
}

export function spendingSlices(entries: Entry[], maxSlices = SLICE_COLORS.length): Slice[] {
  const [kept, rest] = keptAndRest(totalsByCategory(entries), maxSlices)
  const slices: [string, number][] = rest > 0 ? [...kept, [UNCATEGORISED, rest]] : kept
  const whole = slices.reduce((sum, [, total]) => sum + total, 0)
  let startsAt = 0
  return slices.map(([label, total], index) => {
    const share = whole ? total / whole : 0
    const slice = { label, total, share, startsAt, color: SLICE_COLORS[index % SLICE_COLORS.length] ?? '' }
    startsAt += share
    return slice
  })
}
