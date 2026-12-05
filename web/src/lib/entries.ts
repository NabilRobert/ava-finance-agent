// Loading entries for a page: the person's own, or a business's, for one month or all.
import { getJson } from './api'
import { monthRange, type DateRange } from './month'
import type { EntryList, MonthTotal } from './types'

export interface MonthlyTotals {
  since: string
  months: MonthTotal[]
}

export function loadEntries(businessId: string | null, month: string, direction = ''): Promise<EntryList> {
  return getJson<EntryList>('/api/entries', { business_id: businessId, direction, ...monthRange(month) })
}

export function loadMonthly(businessId: string | null, months: number): Promise<MonthlyTotals> {
  return getJson<MonthlyTotals>('/api/entries/monthly', { business_id: businessId, months })
}

export function loadRange(businessId: string | null, range: DateRange, direction = ''): Promise<EntryList> {
  return getJson<EntryList>('/api/entries', { business_id: businessId, direction, ...range })
}
