// Email sign-in and the account's sign-in ways (D73, D74, D82): the calls the email screens
// make. Every limit (a code's digits and minutes, the tries left, the wait before another
// code, the password's minimum) comes back from the server; the screens only show it.
//
// Refusals arrive as ApiError: 401 a wrong code (body.tries_left) or a wrong password, 410 a
// code that is used or expired, 423 a paused password, 429 too many codes
// (body.minutes_left), 403 Turnstile's check failed, 409 an email another account has,
// 422 an address that can't be used, 503 no sender yet.
import { getJson, postJson, putJson, signIn, type SignedIn } from './api'
import type { Lang } from './preferences'

export const WRONG = 401
export const PAUSED = 423
export const GONE = 410
export const TOO_MANY = 429
export const TAKEN = 409
export const CHECK_FAILED = 403
export const BAD_ADDRESS = 422
export const NOT_READY = 503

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
}

export function askEmailCode(email: string, language: Lang, turnstileToken: string): Promise<CodeSent> {
  return signIn<CodeSent>('/api/login/email/code', { email, language, turnstile_token: turnstileToken })
}

export function loginWithEmailCode(email: string, code: string, language: Lang): Promise<SignedIn> {
  return signIn('/api/login/email', { email, code, language })
}

export function loginWithPassword(email: string, password: string): Promise<SignedIn> {
  return signIn('/api/login/password', { email, password })
}

export function signInWays(): Promise<SignInWays> {
  return getJson<SignInWays>('/api/account/sign-in-ways')
}

// A signed-in person's new or changed email, once its code is typed.
export function saveEmail(email: string, code: string, language: Lang): Promise<unknown> {
  return postJson('/api/account/email', { email, code, language })
}

// Other browsers are signed out; this one gets a fresh session and its new CSRF token.
export function savePassword(password: string): Promise<{ csrf_token: string }> {
  return putJson('/api/account/password', { password })
}

// The one-time t.me link that connects Telegram to this account (D73).
export function connectTelegramLink(): Promise<{ url: string; minutes: number }> {
  return postJson('/api/account/telegram')
}
