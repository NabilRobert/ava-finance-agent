// The Google Sheet (A6a, D62): the web's calls to /api/sheet, the shapes they return, and the
// card's state, kept here so the sheet's page can read it beside the card (assets off, no
// Google key), and so one code is asked for at a time (a new code replaces the one Telegram
// showed).
// What Yosan checks and writes is Yosan's (src/ava/api/sheet.py); here is only
// what the card shows of it.
import { reactive } from 'vue'
import { ApiError, getJson, patchJson, postJson } from './api'
import type { Notice } from '@/components/ui/NoticeOptIn.vue'
import type { Lang, Style } from './preferences'
import { forgetOnSignOut } from './session'

const BASE = '/api/sheet'
export const SHEETS_NEW = 'https://sheets.new'
// After a day of Google failing, the card says Yosan keeps trying (design, section 3).
const GOOGLE_DOWN_AFTER_MS = 24 * 60 * 60 * 1000
const MS_PER_MINUTE = 60 * 1000
const TOO_MANY_REQUESTS = 429
const SERVICE_UNAVAILABLE = 503 // no Google key on this server: the card stays hidden

export type SheetStatus = 'connected' | 'lost' | 'paused'
export type SheetProblem =
  | 'not_a_sheets_link'
  | 'cant_open'
  | 'wrong_code'
  | 'not_empty'
  | 'viewer_only'
  | 'code_expired'
  | 'google_busy'
  | 'too_many_tries'

export interface SheetConnection {
  status: SheetStatus
  connected_at: string
  written_at: string | null // the last write; null until the first
  failing_since: string | null // Google failing since then
  lost_reason: 'not_found' | 'forbidden' | null
  link: string
  theme: Style
  language: Lang
}

export interface SheetState {
  assets_on: boolean
  is_on: boolean // the sheet's own notice agreed
  notice_version: number
  entries_on: boolean // the Catatan tabs' own notice agreed (sheet 2.1)
  entries_notice_version: number
  address: string // Yosan's service account, to share the sheet with
  time_zone: string
  connection: SheetConnection | null
}

export interface SheetCode {
  code: string
  expires_at: string
}

export type CheckAnswer =
  { status: 'connected' } | { status: 'problem'; problem: SheetProblem; code?: string; expires_at?: string }

export type RetryAnswer = { status: 'connected' } | { status: 'paused' } | { status: 'problem'; problem: SheetProblem }

export const sheetState = reactive({
  state: null as SheetState | null,
  isUnavailable: false, // no Google key here, or the read failed: see hasFailed
  hasFailed: false,
  code: null as SheetCode | null,
  isReplacing: false, // Ganti sheet: the steps over a connected sheet
})

let reading: Promise<void> | null = null
let coding: Promise<void> | null = null
// Counts sign-outs, so an answer still on its way for the last person is dropped.
let generation = 0

forgetOnSignOut(() => {
  generation += 1
  reading = null
  coding = null
  Object.assign(sheetState, { state: null, isUnavailable: false, hasFailed: false, code: null, isReplacing: false })
})

// One read for both placements; a second asks while the first is on its way get the same.
export function loadSheet(): Promise<void> {
  reading ??= readSheet().finally(() => (reading = null))
  return reading
}

async function readSheet(): Promise<void> {
  const asked = generation
  sheetState.hasFailed = false
  try {
    const state = await getJson<SheetState>(BASE)
    if (asked === generation) sheetState.state = state
  } catch (error) {
    if (asked !== generation) return
    sheetState.isUnavailable = error instanceof ApiError && error.status === SERVICE_UNAVAILABLE
    sheetState.hasFailed = !sheetState.isUnavailable
  }
}

export const fetchSheetNotice = (language: Lang) => getJson<Notice>(`${BASE}/notice`, { language })

export async function chooseSheet(isOn: boolean, noticeVersion: number): Promise<void> {
  await postJson(BASE, { is_on: isOn, notice_version: noticeVersion })
  sheetState.code = null
  sheetState.isReplacing = false
  await readSheet()
}

export const fetchEntriesNotice = (language: Lang) => getJson<Notice>(`${BASE}/entries/notice`, { language })

// The Catatan tabs on (under the notice version shown) or off; the card reads the switch again.
export async function chooseEntries(isOn: boolean, noticeVersion: number): Promise<void> {
  await postJson(`${BASE}/entries`, { is_on: isOn, notice_version: noticeVersion })
  await readSheet()
}

// The code for step 3, made once for both placements and again when asked (an expired one).
export function ensureCode(isNew = false): Promise<void> {
  if (sheetState.code && !isNew) return Promise.resolve()
  const asked = generation
  coding ??= postJson<SheetCode>(`${BASE}/code`)
    .then((code) => {
      if (asked === generation) sheetState.code = code
    })
    .finally(() => (coding = null))
  return coding
}

// Periksa: connected, or the refusal. An expired code comes back with its replacement; a
// wrong one gets a fresh code, since the live one may be Telegram's newer code, not ours.
export async function checkLink(link: string, theme: Style): Promise<CheckAnswer> {
  const answer = await postJson<CheckAnswer>(`${BASE}/check`, { link, theme })
  if (answer.status === 'problem' && answer.code && answer.expires_at) {
    sheetState.code = { code: answer.code, expires_at: answer.expires_at }
  }
  if (answer.status === 'problem' && answer.problem === 'wrong_code') await ensureCode(true)
  if (answer.status === 'connected') {
    sheetState.code = null
    sheetState.isReplacing = false
    await readSheet()
  }
  return answer
}

// Perbarui sekarang: true when queued, false when it was asked less than a minute ago.
export async function refreshSheet(): Promise<boolean> {
  try {
    await postJson(`${BASE}/refresh`)
    return true
  } catch (error) {
    if (error instanceof ApiError && error.status === TOO_MANY_REQUESTS) return false
    throw error
  }
}

export async function changeSheet(changes: { language?: Lang; theme?: Style }): Promise<void> {
  const changed = await patchJson<{ language: Lang; theme: Style }>(BASE, changes)
  const connection = sheetState.state?.connection
  if (connection) Object.assign(connection, changed)
}

// The theme picked on Account follows to a connected sheet, which redraws at its next write.
// A failure leaves the sheet's old colours; picking the theme again tries again.
export async function followStyle(style: Style): Promise<void> {
  const connection = sheetState.state?.connection
  if (!connection || connection.theme === style) return
  await changeSheet({ theme: style }).catch(() => undefined)
}

export async function retrySheet(): Promise<RetryAnswer> {
  const answer = await postJson<RetryAnswer>(`${BASE}/retry`)
  await readSheet()
  return answer
}

export function isGoogleDown(connection: SheetConnection, now: Date = new Date()): boolean {
  if (!connection.failing_since) return false
  return now.getTime() - new Date(connection.failing_since).getTime() >= GOOGLE_DOWN_AFTER_MS
}

// "28 menit lagi": whole minutes left, rounded so 29:59 reads as 30; 0 once expired.
export function minutesLeft(expiresAt: string, now: Date = new Date()): number {
  return Math.max(0, Math.round((new Date(expiresAt).getTime() - now.getTime()) / MS_PER_MINUTE))
}
