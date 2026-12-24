// Email sign-in and the account's sign-in ways (D73, D74, D82, D92): the calls the email
// screens make. Email signs into an existing account only; it never opens one (D92). Every limit (a code's digits and minutes, the tries left, the wait before another
// code, the password's minimum) comes back from the server; the screens only show it.
//
// Refusals arrive as ApiError: 401 a wrong code (body.tries_left) or a wrong password, 410 a
// code that is used or expired (a paused password reads as a wrong one), 429 too many codes
// (body.minutes_left), 403 Turnstile's check failed, 409 an email another account has,
// 422 an address that can't be used, 503 no sender yet, or the sender refused for now
// (reason sending_paused: try later or use Telegram). Adding an email also answers 409 when
// the email clause the page showed is older than the server's.
import { i18n } from '@/i18n'
import { ApiError, deleteJson, getJson, postJson, putJson, signIn, type SignedIn } from './api'
import { failureMessage } from './failure'
import { savedStyle, type Lang } from './preferences'
import type { Me } from './types'

export const WRONG = 401
export const GONE = 410
export const TOO_MANY = 429
export const TAKEN = 409
export const CHECK_FAILED = 403
export const BAD_ADDRESS = 422
export const NOT_READY = 503
// A Sign in code that proved an inbox on no account (404 with this reason): the page offers
// Create an account or another email, and nothing was opened (the Sign in / Create choice).
export const NO_ACCOUNT_STATUS = 404
export const NO_ACCOUNT_REASON = 'no_account'
const SENDING_PAUSED = 'sending_paused' // a 503 reason: the sender refused for now
// A web sign-up that connects no chat is deleted after this many days (Ava's
// deletion/unconnected.py: UNCONNECTED_LIFETIME), so signing out keeps it that long.
export const UNCONNECTED_DAYS = 7

export interface CodeSent {
  minutes: number
  code_digits: number
}

export interface SignInWays {
  email: string | null
  has_password: boolean
  password_min_length: number
  has_telegram: boolean
  username: string | null
  email_notice_version: number // the email clause shown before adding an email (D92)
  can_remove_email: boolean // Telegram or WhatsApp is another way in
}

// One way to ask for a code: the sign-in page's, or Account's add-email.
export type CodeAsker = (email: string, language: Lang, turnstileToken: string) => Promise<CodeSent>

// Turnstile's key while email sign-in is on (D82), else null: the email forms show only then.
export function emailSiteKeyOf(me: Me | null): string | null {
  return me?.email_signin ? (me.turnstile_site_key ?? null) : null
}

// The same answer whether or not the address is on an account: the page can't tell (D92).
export function askEmailCode(email: string, language: Lang, turnstileToken: string): Promise<CodeSent> {
  // The theme this browser shows goes too: the email takes its look (D96).
  const body = { email, language, style: savedStyle(), turnstile_token: turnstileToken }
  return signIn<CodeSent>('/api/login/email/code', body)
}

// A code to the address a signed-in person adds, once they accepted the email clause.
export function askAddEmailCode(
  email: string,
  language: Lang,
  turnstileToken: string,
  noticeVersion: number,
): Promise<CodeSent> {
  const body = {
    email,
    language,
    style: savedStyle(),
    turnstile_token: turnstileToken,
    accepted_notice_version: noticeVersion,
  }
  return postJson<CodeSent>('/api/account/email/code', body)
}

// `isSignUp`: sent from Create an account, so an inbox on no account starts a newcomer
// (D94). From Sign in it answers 404 `no_account` instead (isNoAccount), opening nothing.
export function loginWithEmailCode(email: string, code: string, language: Lang, isSignUp = false): Promise<SignedIn> {
  return signIn('/api/login/email', { email, code, language, is_sign_up: isSignUp })
}

export function isNoAccount(error: unknown): boolean {
  return error instanceof ApiError && error.status === NO_ACCOUNT_STATUS && error.body.reason === NO_ACCOUNT_REASON
}

// "Create an account" after a Sign in code found no account: the server kept the inbox it
// proved, for a few minutes, so no second code is needed. A 410 means that time ran out.
export function signUpWithProvenEmail(): Promise<SignedIn> {
  return signIn('/api/login/email/sign-up', {})
}

// Forgot password (D92): the emailed code sets the new password and signs in; every other
// browser is signed out and the bot tells the person. 422 here is a password that's too short.
export function resetPassword(email: string, code: string, password: string, language: Lang): Promise<SignedIn> {
  return signIn('/api/login/password-reset', { email, code, password, language })
}

export function loginWithPassword(email: string, password: string, turnstileToken: string): Promise<SignedIn> {
  return signIn('/api/login/password', { email, password, turnstile_token: turnstileToken })
}

export function signInWays(): Promise<SignInWays> {
  return getJson<SignInWays>('/api/account/sign-in-ways')
}

// A signed-in person's new or changed email, once its code is typed; the clause is recorded.
export function saveEmail(email: string, code: string, language: Lang, noticeVersion: number): Promise<unknown> {
  return postJson('/api/account/email', { email, code, language, accepted_notice_version: noticeVersion })
}

// The email and the password go; like a password change, only this browser stays signed in.
export function removeEmail(): Promise<{ csrf_token: string }> {
  return deleteJson('/api/account/email')
}

// Other browsers are signed out; this one gets a fresh session and its new CSRF token.
export function savePassword(password: string): Promise<{ csrf_token: string }> {
  return putJson('/api/account/password', { password })
}

// The one-time t.me link that connects Telegram to this account (D73).
export function connectTelegramLink(): Promise<{ url: string; minutes: number }> {
  return postJson('/api/account/telegram')
}

// The refusals that need no number, by status. 401 and 429 carry one (tries, minutes).
const REFUSAL_KEYS: Record<number, string> = {
  [CHECK_FAILED]: 'email.start.checkFailed',
  [BAD_ADDRESS]: 'email.start.badEmail',
  [NOT_READY]: 'email.start.notReady',
  [TAKEN]: 'email.account.taken',
  [GONE]: 'email.code.expired',
}

export function numberIn(error: unknown, field: string): number | null {
  if (!(error instanceof ApiError)) return null
  const value = error.body[field]
  return typeof value === 'number' ? value : null
}

// What to tell the person when an email call is refused, in the interface language.
export function emailFailureMessage(error: unknown): string {
  const { t } = i18n.global
  if (!(error instanceof ApiError)) return failureMessage(error)
  if (error.reason === SENDING_PAUSED) return t('email.start.sendingPaused') // Resend's quota
  if (error.status === TOO_MANY) return t('email.start.tooMany', { minutes: numberIn(error, 'minutes_left') ?? 1 })
  if (error.status === WRONG) {
    const tries = numberIn(error, 'tries_left')
    return tries === null ? t('email.password.wrong') : t('email.code.wrong', { tries })
  }
  const key = REFUSAL_KEYS[error.status]
  return key ? t(key) : failureMessage(error)
}
