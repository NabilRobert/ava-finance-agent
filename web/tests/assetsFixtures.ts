// Holdings as the assets tests use them: one line with what a test changes, and the worth
// those lines add up to (Yosan adds them up for real; here the sums are only for the shape),
// with the person's own kinds (D61) when a test gives some, and one holding as the drawer opens it.
import type { HoldingDetail, Worth, WorthLine } from '@/lib/assets'
import type { CustomKind } from '@/lib/customKinds'

export function aLine(changes: Partial<WorthLine> = {}): WorthLine {
  return {
    holding_id: 'h1',
    side: 'owned',
    kind: 'savings',
    custom_kind_id: null,
    name: 'Main savings',
    unit: 'IDR',
    amount_minor: 1_000_000,
    value: 1_000_000,
    price: null,
    price_at: null,
    price_source: null,
    is_estimate: false,
    yearly_rate_bps: null,
    is_stale: false,
    is_liquid: true, // savings, as Yosan counts it (D95)
    ...changes,
  }
}

export function aWorth(lines: WorthLine[], customKinds: CustomKind[] = []): Worth {
  const sum = (side: string) => lines.filter((l) => l.side === side).reduce((s, l) => s + (l.value ?? 0), 0)
  const [owned, owed] = [sum('owned'), sum('owed')]
  const excluded = lines.filter((l) => l.value === null).length
  const liquid = lines.filter((l) => l.side === 'owned' && l.is_liquid).reduce((s, l) => s + (l.value ?? 0), 0)
  const totals = { owned, owed, net: owned - owed, excluded, liquid, not_liquid: owned - liquid }
  return { day: '2026-12-14', home_currency: 'IDR', ...totals, lines, custom_kinds: customKinds, price_credit: 'x' }
}

// A gold bar as the drawer loads it: two dated amounts, newest first.
export function aDetail(changes: Partial<HoldingDetail> = {}): HoldingDetail {
  return {
    holding_id: 'gold',
    side: 'owned',
    kind: 'gold',
    custom_kind_id: null,
    name: 'Gold bar',
    description: null,
    unit: 'XAU',
    added_on: '2026-03-15',
    changed_on: '2026-12-02',
    closed_on: null,
    yearly_rate_bps: null,
    purchase_price_minor: null,
    purchase_currency: null,
    purchase_on: null,
    is_liquid_chosen: null,
    amounts: [
      { amount_id: 'a1', on_day: '2026-12-02', amount_minor: 10000, edited_at: null },
      { amount_id: 'a2', on_day: '2026-08-15', amount_minor: 7500, edited_at: null },
    ],
    line: aLine({ holding_id: 'gold', kind: 'gold', name: 'Gold bar', unit: 'XAU', amount_minor: 10000 }),
    ...changes,
  }
}
