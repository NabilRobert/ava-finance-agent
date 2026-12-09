// Loading entries for a page, the person's own or a business's, and changing or deleting
// a saved one (D32).
import { deleteJson, getJson, patchJson } from './api'
import { monthRange, type DateRange } from './month'
import type { DayRange, Grain } from './dateRange'
import type { Entry, EntryChanges, EntryList, MonthTotal, RangeHighlights, RangeTotals } from './types'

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

export function loadTotals(businessId: string | null, range: DayRange, grain: Grain): Promise<RangeTotals> {
  return getJson<RangeTotals>('/api/entries/totals', {
    business_id: businessId,
    date_from: range.from,
    date_to: range.to,
    grain,
  })
}

export function loadHighlights(businessId: string | null, range: DayRange): Promise<RangeHighlights> {
  return getJson<RangeHighlights>('/api/entries/highlights', {
    business_id: businessId,
    date_from: range.from,
    date_to: range.to,
  })
}

export function loadRange(businessId: string | null, range: DateRange, direction = ''): Promise<EntryList> {
  return getJson<EntryList>('/api/entries', { business_id: businessId, direction, ...range })
}

export async function changeEntry(entryId: string, changes: EntryChanges, businessId: string | null): Promise<Entry> {
  const answer = await patchJson<{ entry: Entry }>(`/api/entries/${entryId}`, { ...changes, business_id: businessId })
  return answer.entry
}

export async function deleteEntry(entryId: string, businessId: string | null): Promise<void> {
  await deleteJson(`/api/entries/${entryId}`, { business_id: businessId })
}
