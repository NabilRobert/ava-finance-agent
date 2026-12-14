// Holdings as the assets tests use them: one line with what a test changes, and the worth
// those lines add up to (Yosan adds them up for real; here the sums are only for the shape),
// with the person's own kinds (D61) when a test gives some.
import type { Worth, WorthLine } from '@/lib/assets'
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
    ...changes,
  }
}

export function aWorth(lines: WorthLine[], customKinds: CustomKind[] = []): Worth {
  const sum = (side: string) => lines.filter((l) => l.side === side).reduce((s, l) => s + (l.value ?? 0), 0)
  const [owned, owed] = [sum('owned'), sum('owed')]
  const excluded = lines.filter((l) => l.value === null).length
  const totals = { owned, owed, net: owned - owed, excluded }
  return { day: '2026-12-14', home_currency: 'IDR', ...totals, lines, custom_kinds: customKinds, price_credit: 'x' }
}
