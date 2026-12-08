// Which currency the totals and charts show (D39). Rupiah and yen are never added together,
// so a page shows one at a time: the only one there is, or else the person's pick on the
// Rp / ¥ switch, which starts on their home currency. A business's view is always rupiah.

import type { Currency } from './money'
import { session } from './session'
import type { MonthTotal } from './types'

export function shownCurrency(available: Currency[]): Currency {
  if (session.businessId) return 'IDR'
  const [only] = available
  if (available.length === 1 && only) return only
  return session.currency ?? session.me?.home_currency ?? 'IDR'
}

// The currencies the totals hold, so the switch shows only when there is a choice.
export function currenciesIn(
  totals: Record<string, Record<string, number>>,
  months: Pick<MonthTotal, 'currency'>[] = [],
): Currency[] {
  const found = new Set<string>(months.map((month) => month.currency))
  for (const byCurrency of Object.values(totals)) {
    for (const currency of Object.keys(byCurrency)) found.add(currency)
  }
  return [...found].sort() as Currency[]
}
