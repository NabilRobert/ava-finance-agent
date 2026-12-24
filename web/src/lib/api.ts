// The browser's only way to the server: same-origin requests to /api.
//
// The session is an HTTP-only cookie the browser sends by itself; scripts never
// see it. Every change (any method but GET) carries the session's CSRF token,
// which /api/me hands out. A failed request throws ApiError with Ava's reason
// ("awaiting_approval", "not_a_member", ...) or the server's message.

import type { TelegramLoginUser } from './telegram'
import type { AnswerEvent } from './types'

let csrfToken = ''

export function setCsrfToken(token: string): void {
  csrfToken = token
}

export class ApiError extends Error {
  readonly status: number
  readonly reason: string
  readonly body: Record<string, unknown> // Ava's whole answer, e.g. what became of a gone draft

  constructor(status: number, reason: string, body: Record<string, unknown> = {}) {
    super(reason)
    this.status = status
    this.reason = reason
    this.body = body
  }
}

type Query = Record<string, string | number | null | undefined>

function urlFor(path: string, query?: Query): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined && value !== '') params.set(key, String(value))
  }
  const search = params.toString()
  return search ? `${path}?${search}` : path
}

async function send(method: string, path: string, body?: unknown, query?: Query): Promise<Response> {
  const headers: Record<string, string> = {}
  if (method !== 'GET') headers['X-CSRF-Token'] = csrfToken
  let payload: BodyInit | undefined
  if (body instanceof FormData) {
    payload = body
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const response = await fetch(urlFor(path, query), { method, headers, body: payload, credentials: 'same-origin' })
  if (!response.ok) throw await errorOf(response)
  return response
}

// FastAPI's own check of a request's shape answers {"detail": [{type, loc, msg}, ...]}: a
// list, never shown as it is, so it reads as this one reason.
const INVALID_REQUEST = 'invalid_request'

function reasonOf(body: { reason?: unknown; detail?: unknown }, response: Response): string {
  if (typeof body.reason === 'string') return body.reason
  if (typeof body.detail === 'string') return body.detail
  return body.detail === undefined ? response.statusText : INVALID_REQUEST
}

async function errorOf(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as Record<string, unknown>
    return new ApiError(response.status, reasonOf(body, response), body)
  } catch {
    return new ApiError(response.status, response.statusText)
  }
}

export async function getJson<T>(path: string, query?: Query): Promise<T> {
  return (await (await send('GET', path, undefined, query)).json()) as T
}

export async function postJson<T>(path: string, body: unknown = {}): Promise<T> {
  return (await (await send('POST', path, body)).json()) as T
}

export async function patchJson<T>(path: string, body: unknown): Promise<T> {
  return (await (await send('PATCH', path, body)).json()) as T
}

export async function putJson<T>(path: string, body: unknown): Promise<T> {
  return (await (await send('PUT', path, body)).json()) as T
}

export async function postForm<T>(path: string, form: FormData): Promise<T> {
  return (await (await send('POST', path, form)).json()) as T
}

export async function deleteJson<T>(path: string, query?: Query): Promise<T> {
  return (await (await send('DELETE', path, undefined, query)).json()) as T
}

export type SignedIn = { status: string; csrf_token: string }

// Before a session there is no CSRF token: X-Requested-With proves it came from this page.
// Signing in and reporting a code (D97) post this way.
export async function postFromPage<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'ava' },
    body: JSON.stringify(body),
    credentials: 'same-origin',
  })
  if (!response.ok) throw await errorOf(response)
  return (await response.json()) as T
}

export function signIn<T = SignedIn>(path: string, body: unknown): Promise<T> {
  return postFromPage<T>(path, body)
}

// `isSignUp`: from Create an account (or a page with no choice, as before): a Telegram Yosan
// doesn't know goes on to the agreement (D35). From Sign in it answers 404 `no_account`
// (isNoAccount in lib/emailSignin.ts) and opens nothing. The flag rides in the query, since
// Telegram's signature covers every field of the body.
export function login(user: TelegramLoginUser, isSignUp = false): Promise<SignedIn> {
  return signIn(`/api/login?sign_up=${String(isSignUp)}`, user)
}

// "Create an account" after Sign in found no account for this Telegram: the server kept the
// login it verified, for a few minutes, so Telegram needn't be pressed again. 410: too late.
export function signUpWithProvenTelegram(): Promise<SignedIn> {
  return signIn('/api/login/telegram/sign-up', {})
}

// A one-time link from the bot's /web (D77): the token from the address with the code from
// the chat. A wrong code is an ApiError 401 whose body says the tries left; a link that is
// used, expired or locked is a 410.
export function loginWithLink(token: string, code: string): Promise<SignedIn> {
  return signIn('/api/login/link', { token, code })
}

// Whose link it is, and the limits the page shows, all from the server.
export interface LinkPreview {
  display_name: string | null
  username: string | null
  tries_left: number
  code_digits: number
  minutes: number
}

// Whose name a link shows, before the tap; the link stays unspent (D36).
export async function previewLink(token: string): Promise<LinkPreview> {
  const response = await fetch('/api/login/link/preview', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'ava' },
    body: JSON.stringify({ token }),
    credentials: 'same-origin',
  })
  if (!response.ok) throw await errorOf(response)
  return (await response.json()) as LinkPreview
}

// The events of a JSON-lines stream, as each line arrives, even when a line spans chunks.
export async function* readJsonLines(stream: ReadableStream<Uint8Array>): AsyncGenerator<AnswerEvent> {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    pending += decoder.decode(value, { stream: true })
    const lines = pending.split('\n')
    pending = lines.pop() ?? ''
    for (const line of lines) if (line.trim()) yield JSON.parse(line) as AnswerEvent
  }
  if (pending.trim()) yield JSON.parse(pending) as AnswerEvent
}

export async function ask(question: string, businessId: string | null): Promise<AsyncGenerator<AnswerEvent>> {
  const response = await send('POST', '/api/questions', { question, business_id: businessId })
  if (!response.body) throw new ApiError(response.status, 'no answer came back')
  return readJsonLines(response.body)
}
