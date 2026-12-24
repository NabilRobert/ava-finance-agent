// The emailed-code step SignIn is on, kept for this tab (sessionStorage), so a look at the
// agreement or "What is Yosan?" and back finds the code page again instead of asking for a
// second code. The tab forgets it when it closes, SignIn on leaving the step, and the session
// whenever the server says this browser is signed in (a sign-in from another tab, bug 99).
// A step is kept only while its code still works, and with the time it was sent.
import type { CodeSent } from './emailSignin'

export interface CodeStep {
  email: string
  sent: CodeSent
  isReset: boolean // the code is for a new password, not a sign-in
  isSignUp: boolean // asked for on the Create way, so a code for no account opens one
}

const STORAGE_KEY = 'yosan-code-step'
const MS_PER_MINUTE = 60_000
// What a kept step may say, around the server's 6 digits and 5 minutes
// (src/ava/signin/email_codes.py), so a tampered value can't draw 0 or 5,000 boxes.
const CODE_DIGITS_RANGE = { min: 4, max: 12 }
const CODE_MINUTES_RANGE = { min: 1, max: 60 }

function isWholeIn(value: unknown, range: { min: number; max: number }): boolean {
  return typeof value === 'number' && Number.isInteger(value) && value >= range.min && value <= range.max
}

function isCodeSent(value: unknown): value is CodeSent {
  if (typeof value !== 'object' || value === null) return false
  if (!('minutes' in value) || !isWholeIn(value.minutes, CODE_MINUTES_RANGE)) return false
  return 'code_digits' in value && isWholeIn(value.code_digits, CODE_DIGITS_RANGE)
}

interface StoredFields {
  email: string
  isReset: boolean
  sentAt: number // when it was kept, in ms since 1970 (Date.now())
}

function hasStoredFields(value: object): value is StoredFields {
  if (!('email' in value) || typeof value.email !== 'string') return false
  if (!('isReset' in value) || typeof value.isReset !== 'boolean') return false
  return 'sentAt' in value && typeof value.sentAt === 'number'
}

// A step kept before the Create way had no `isSignUp`: it was a sign-in, the safe reading.
function isSignUpOf(value: object): boolean {
  return 'isSignUp' in value && value.isSignUp === true
}

// A step as stored, with the time it was kept, or null when what is stored isn't one.
function keptStepOf(value: unknown): (CodeStep & { sentAt: number }) | null {
  if (typeof value !== 'object' || value === null || !hasStoredFields(value)) return null
  if (!('sent' in value) || !isCodeSent(value.sent)) return null
  const sent = { minutes: value.sent.minutes, code_digits: value.sent.code_digits }
  return { email: value.email, sent, isReset: value.isReset, isSignUp: isSignUpOf(value), sentAt: value.sentAt }
}

function isStillWorking(sentAt: number, minutes: number): boolean {
  const age = Date.now() - sentAt
  return age >= 0 && age < minutes * MS_PER_MINUTE
}

// The step kept in this tab, or null when there is none, its code has run out, or what is
// kept isn't one.
export function keptCodeStep(): CodeStep | null {
  let parsed: unknown
  try {
    const kept = window.sessionStorage.getItem(STORAGE_KEY)
    if (kept === null) return null
    parsed = JSON.parse(kept)
  } catch {
    return null // blocked storage, or not JSON: someone else's value under the key
  }
  const step = keptStepOf(parsed)
  if (step === null || !isStillWorking(step.sentAt, step.sent.minutes)) return null
  return { email: step.email, sent: step.sent, isReset: step.isReset, isSignUp: step.isSignUp }
}

// Keeps the step as sent now, or forgets it with null.
export function keepCodeStep(step: CodeStep | null): void {
  try {
    if (step === null) window.sessionStorage.removeItem(STORAGE_KEY)
    else window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ ...step, sentAt: Date.now() }))
  } catch {
    // A private window or blocked storage: the code page lasts until the page leaves it.
  }
}
