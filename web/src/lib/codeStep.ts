// The emailed-code step SignIn is on, kept for this tab (sessionStorage), so a look at the
// agreement or "What is Yosan?" and back finds the code page again instead of asking for a
// second code. The tab forgets it when it closes; SignIn forgets it on leaving the step.
import type { CodeSent } from './emailSignin'

export interface CodeStep {
  email: string
  sent: CodeSent
  isReset: boolean // the code is for a new password, not a sign-in
}

const STORAGE_KEY = 'yosan-code-step'

function isCodeSent(value: unknown): value is CodeSent {
  if (typeof value !== 'object' || value === null) return false
  return (
    'minutes' in value &&
    typeof value.minutes === 'number' &&
    'code_digits' in value &&
    typeof value.code_digits === 'number'
  )
}

function isCodeStep(value: unknown): value is CodeStep {
  if (typeof value !== 'object' || value === null) return false
  if (!('email' in value) || typeof value.email !== 'string') return false
  if (!('isReset' in value) || typeof value.isReset !== 'boolean') return false
  return 'sent' in value && isCodeSent(value.sent)
}

// The step kept in this tab, or null when there is none or what is kept isn't one.
export function keptCodeStep(): CodeStep | null {
  const kept = sessionStorage.getItem(STORAGE_KEY)
  if (kept === null) return null
  try {
    const parsed: unknown = JSON.parse(kept)
    return isCodeStep(parsed) ? parsed : null
  } catch {
    return null // not JSON: someone else's value under the key
  }
}

// Keeps the step, or forgets it with null.
export function keepCodeStep(step: CodeStep | null): void {
  if (step === null) sessionStorage.removeItem(STORAGE_KEY)
  else sessionStorage.setItem(STORAGE_KEY, JSON.stringify(step))
}
