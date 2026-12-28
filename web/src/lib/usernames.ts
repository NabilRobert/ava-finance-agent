// A person's Yosan username (D144): the shapes /api/username answers with, and the calls.
// Ava normalises, checks and counts the change limit; the page only shows what it says.
import { getJson, postJson } from './api'

// Ava's rule (src/ava/people/usernames.py: MIN_LENGTH, MAX_LENGTH), said in the field's hint.
export const USERNAME_MIN_LENGTH = 3
export const USERNAME_MAX_LENGTH = 20
// One more than the rule, so a typed "@citra" still fits: Ava drops the @.
export const USERNAME_MAX_TYPED = USERNAME_MAX_LENGTH + 1
// How long typing pauses before the name is checked: about a word's gap, so a name typed
// in one go is checked once, well inside the web's 30 checks a minute.
export const CHECK_PAUSE_MS = 400

export type UsernameProblem = 'too_short' | 'too_long' | 'not_a_letter_first' | 'bad_characters' | 'refused'
export type CheckOutcome = 'free' | 'own' | 'taken' | 'invalid'
export type SaveOutcome = 'set' | 'same' | 'already_set' | 'taken' | 'invalid' | 'change_limit'

export interface UsernameState {
  username: string | null // null: not set yet
  suggestion: string // a free one, worked out now and never saved
  changes_left: number
  next_change_on: string | null // ISO date a change comes back; null while some are left
}

export interface CheckedName {
  outcome: CheckOutcome
  problem: UsernameProblem | null // for invalid
  suggestion: string | null // for taken and invalid
}

export interface SavedName {
  outcome: SaveOutcome
  username: string | null
  problem: UsernameProblem | null
  suggestion: string | null
  next_change_on: string | null
}

export function loadUsername(): Promise<UsernameState> {
  return getJson<UsernameState>('/api/username')
}

export function checkUsername(name: string): Promise<CheckedName> {
  return getJson<CheckedName>('/api/username/check', { name })
}

export function saveUsername(username: string): Promise<SavedName> {
  return postJson<SavedName>('/api/username', { username })
}
