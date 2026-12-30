// "Laporkan / Usulkan" and the admin's inbox (D98). Anyone let in sends a problem or an idea
// from any page (the header's flag, or Account's row) through one form; the admin reads them
// on Admin → Reports, marks each new, seen or done with a private note, and answers once:
// with a fixed reply, whose words live in the i18n files, or in their own words (D159). It
// reaches the person on Telegram or with their next WhatsApp message. A sign-in code report
// (D97), sent from the code email's page, is approved or rejected with a reason the admin
// types. What the admin types, the person reads as written. Shown only while REPORTS_ON is
// on (/api/me's `reports`).
import { reactive } from 'vue'
import { i18n } from '@/i18n'
import { ApiError, getJson, patchJson, postJson } from './api'
import { failureMessage, isSensitiveRefusal } from './failure'
import type { Me } from './types'

// The same limits Ava keeps (src/ava/content/report_tables.py, src/ava/reports/vocabulary.py).
export const MAX_REPORT_CHARS = 2000
export const MAX_NOTE_CHARS = 1000
export const MAX_REASON_CHARS = 500
export const REPORTS_PER_DAY = 5

/** Whether Laporkan / Usulkan, and "lapor" in the chats, take this person's report. */
export function canReport(me: Me | null): boolean {
  return me?.reports === true && me.status === 'approved'
}

// What a person sends from the form; the inbox also holds code reports (D97).
export const REPORT_KINDS = ['bug', 'idea'] as const
export type ReportKind = (typeof REPORT_KINDS)[number]
export const INBOX_KINDS = [...REPORT_KINDS, 'code'] as const
export type InboxKind = (typeof INBOX_KINDS)[number]
export const REPORT_STATUSES = ['new', 'seen', 'done'] as const
export type ReportStatus = (typeof REPORT_STATUSES)[number]
export type ReportChannel = 'web' | 'telegram' | 'whatsapp' | 'email'
export type ReplyKey =
  | 'fixed'
  | 'already_known'
  | 'works_as_intended'
  | 'planned'
  | 'not_planned'
  | 'need_detail'
  | 'approved'
  | 'rejected'
  | 'custom' // the admin's own words are the whole reply

// One report as the inbox shows it (InboxReportResponse in src/ava/api/report_models.py).
export interface InboxReport {
  report_id: string
  reference: string // "3F2A6C": how the admin and the person name it, kept with the report
  user_id: string
  kind: InboxKind
  text: string
  channel: ReportChannel
  page: string | null // null: sent from a chat
  app_version: string
  sent_at: string
  status: ReportStatus
  closed_at: string | null // null: not done
  note: string | null // null: no note
  reply: ReplyKey | null // null: not answered yet
  replied_at: string | null // null: not answered yet
  reason: string | null // what the admin typed; null: fixed words only, or not answered yet
  told_on: 'telegram' | 'whatsapp' | null // where a reply reaches them; null: no chat connected
  replies: ReplyKey[] // the replies that fit its kind
  reasoned_replies: ReplyKey[] // those of them that need words the admin types
}

export interface Inbox {
  reports: InboxReport[]
  new_count: number
}

// '' is every kind, or every status.
export interface InboxFilter {
  kind: InboxKind | ''
  status: ReportStatus | ''
  reference: string // as a person quoted it ("#3f2a6c"); '' is any
}

// A reply, with what the admin typed when it takes any (reasoned_replies).
export interface ReportReply {
  reply: ReplyKey
  reason?: string
}

export interface ReportChange {
  status?: ReportStatus
  note?: string // '' clears it
}

// Whether a report's text can go: something written, within the limit (trimmed, as Ava
// keeps it).
export function isWithinLimit(text: string, limit: number): boolean {
  const length = text.trim().length
  return length > 0 && length <= limit
}

// Shared by every page: whether the form is open, and the admin's count of new reports for
// the navigation's badge.
export const reportsState = reactive({ isFormOpen: false, newCount: 0 })

export function openReportForm(): void {
  reportsState.isFormOpen = true
}

export function closeReportForm(): void {
  reportsState.isFormOpen = false
}

export async function sendReport(kind: ReportKind, text: string, page: string): Promise<void> {
  await postJson('/api/reports', { kind, text, page })
}

export async function loadInbox(filter: InboxFilter): Promise<Inbox> {
  const inbox = await getJson<Inbox>('/api/admin/reports', {
    kind: filter.kind,
    status: filter.status,
    reference: filter.reference.trim(),
  })
  reportsState.newCount = inbox.new_count
  return inbox
}

// The badge's count, without the list: only the new ones are asked for.
export async function loadNewCount(): Promise<void> {
  await loadInbox({ kind: '', status: 'new', reference: '' })
}

export async function changeReport(reportId: string, change: ReportChange): Promise<void> {
  await patchJson(`/api/admin/reports/${reportId}`, change)
}

export async function replyToReport(reportId: string, reply: ReportReply): Promise<void> {
  await postJson(`/api/admin/reports/${reportId}/reply`, reply)
}

// Ava's refusals of a reply the admin can put right, in words; anything else as usual.
export function replyFailure(error: unknown): string {
  const { t } = i18n.global
  if (isSensitiveRefusal(error)) return t('reports.replySensitive')
  if (error instanceof ApiError && error.reason === 'already_answered') return t('reports.alreadyAnswered')
  return failureMessage(error)
}

// Ava's two refusals of a report, in the person's words; anything else as usual.
export function reportFailure(error: unknown): string {
  const { t } = i18n.global
  if (error instanceof ApiError && error.reason === 'sensitive_number') return t('add.sensitive')
  if (error instanceof ApiError && error.reason === 'daily_limit') {
    return t('reports.dailyLimit', { limit: REPORTS_PER_DAY })
  }
  return failureMessage(error)
}
