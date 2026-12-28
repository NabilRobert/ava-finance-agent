// A person's Yosan username (D144): the shapes /api/username answers with, and the calls.
// Ava normalises, checks and counts the change limit; the page only shows what it says.
import { ApiError, getJson, postJson } from './api'

// Ava's rule (src/ava/people/usernames.py: MIN_LENGTH, MAX_LENGTH), said in the field's hint.
export const USERNAME_MIN_LENGTH = 3
export const USERNAME_MAX_LENGTH = 20
// One more than the rule, so a typed "@citra" still fits: Ava drops the @.
export const USERNAME_MAX_TYPED = USERNAME_MAX_LENGTH + 1
// The change limit's window (src/ava/people/username_service.py: CHANGE_WINDOW). Ava's answer
// says how many changes are left, not the window, so Akun's note takes it from here.
export const USERNAME_CHANGE_WINDOW_DAYS = 30
// How long typing pauses before the name is checked: about a word's gap, so a name typed
// in one go is checked once, well inside the web's 30 checks a minute.
export const CHECK_PAUSE_MS = 400
// The web's answer when a person checks or saves more than 30 names a minute (bug 186).
const TOO_MANY_STATUS = 429

export type UsernameProblem = 'too_short' | 'too_long' | 'not_a_letter_first' | 'bad_characters' | 'refused'
// 'too_many' is the web's own, never Ava's: the 30 a minute were used (bug 186). It isn't
// "Ava is away": the page says so and keeps the name, and a try a little later works.
export type CheckOutcome = 'free' | 'own' | 'taken' | 'invalid' | 'too_many'
export type SaveOutcome = 'set' | 'same' | 'already_set' | 'taken' | 'invalid' | 'change_limit' | 'too_many'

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

function isTooMany(error: unknown): boolean {
  return error instanceof ApiError && error.status === TOO_MANY_STATUS
}

// Throws when Ava is away; the limit comes back as 'too_many'.
export async function checkUsername(name: string): Promise<CheckedName> {
  try {
    return await getJson<CheckedName>('/api/username/check', { name })
  } catch (error) {
    if (!isTooMany(error)) throw error
    return { outcome: 'too_many', problem: null, suggestion: null }
  }
}

// Throws when Ava is away; the limit comes back as 'too_many'.
export async function saveUsername(username: string): Promise<SavedName> {
  try {
    return await postJson<SavedName>('/api/username', { username })
  } catch (error) {
    if (!isTooMany(error)) throw error
    return { outcome: 'too_many', username: null, problem: null, suggestion: null, next_change_on: null }
  }
}

// What the field shows after a save that didn't set a name: taken, invalid or too many
// tries. null when they have a username: set, the same, already set, or a change limit.
export function refusalOf(saved: SavedName): CheckedName | null {
  if (saved.outcome === 'taken' || saved.outcome === 'invalid' || saved.outcome === 'too_many') {
    return { outcome: saved.outcome, problem: saved.problem, suggestion: saved.suggestion }
  }
  return null
}
