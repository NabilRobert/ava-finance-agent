// The number the operator may reach a payer on (D153): the calls behind Paket's card. Ava
// reads what was typed into one form and says what is wrong with it; the page keeps no rules.
import { deleteJson, putJson } from './api'

// The server's own cap (src/ava/api/contact_number.py: TYPED_MAX_CHARS), far over any number.
export const NUMBER_MAX_TYPED = 100
const PATH = '/api/plan/contact-number'

export type NumberProblem = 'not_a_number' | 'too_short' | 'too_long' | 'no_country'

export interface SavedNumber {
  number: string | null // the one they have now, as +62…; null: still none
  problem: NumberProblem | null // why the typed one wasn't saved; null: it was
}

export function saveContactNumber(number: string): Promise<SavedNumber> {
  return putJson<SavedNumber>(PATH, { number })
}

export function removeContactNumber(): Promise<SavedNumber> {
  return deleteJson<SavedNumber>(PATH)
}
