// A saved entry as the edit form holds it, and the changes the form makes, shared by the
// person's own edit drawer and the admin's fix drawer (EntryDrawer, EntryFixDrawer).
import { amountForInput } from './money'
import type { Entry, EntryChanges } from './types'

// The longest name an entry or a draft may have: transaction_name is String(200) in
// src/ava/content/tables.py, for both.
export const MAX_NAME_LENGTH = 200

export interface EditedEntry {
  name: string
  amount: string // as typed: "87.500"
  date: string // YYYY-MM-DD
  time: string // HH:MM; '' for an entry from before times were kept
  direction: Entry['direction']
  category: string // '' while none is picked
}

// What the form needs from an entry: the person's own, or one on Proses Yosan.
export type EditableEntry = Pick<
  Entry,
  'transaction_name' | 'amount_minor' | 'currency' | 'occurred_on' | 'occurred_time' | 'direction' | 'category'
>

export function editedFrom(entry: EditableEntry): EditedEntry {
  return {
    name: entry.transaction_name,
    amount: amountForInput(entry.amount_minor, entry.currency),
    date: entry.occurred_on,
    time: entry.occurred_time ?? '',
    direction: entry.direction,
    category: entry.category ?? '',
  }
}

// Every field as the form shows it; the kind only where the form lets it change.
export function changesFrom(form: EditedEntry, amount: number, canChangeKind = true): EntryChanges {
  const changes: EntryChanges = { transaction_name: form.name.trim(), amount_minor: amount, occurred_on: form.date }
  if (canChangeKind) changes.direction = form.direction
  if (form.category) changes.category = form.category
  if (form.time) changes.occurred_time = form.time
  return changes
}
