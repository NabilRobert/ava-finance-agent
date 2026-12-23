// "Laporkan / Usulkan" and the admin's inbox (D98). Anyone let in sends a problem or an idea
// from any page (the header's flag, or Account's row) through one form; the admin reads them
// on Admin → Reports, marks each new, seen or done with a private note, and answers with one
// fixed reply, which reaches the person on Telegram or with their next WhatsApp message.
// The words of every reply live in the i18n files; nothing the admin types reaches anyone.
// Shown only while REPORTS_ON is on (/api/me's `reports`).
import { reactive } from 'vue'
import { i18n } from '@/i18n'
import { ApiError, getJson, patchJson, postJson } from './api'
import { failureMessage } from './failure'

// The same limits Ava keeps (src/ava/content/report_tables.py, src/ava/reports/vocabulary.py).
export const MAX_REPORT_CHARS = 2000
export const MAX_NOTE_CHARS = 1000
export const REPORTS_PER_DAY = 5

export const REPORT_KINDS = ['bug', 'idea'] as const
export type ReportKind = (typeof REPORT_KINDS)[number]
export const REPORT_STATUSES = ['new', 'seen', 'done'] as const
export type ReportStatus = (typeof REPORT_STATUSES)[number]
export type ReportChannel = 'web' | 'telegram' | 'whatsapp'
export type ReplyKey = 'fixed' | 'already_known' | 'works_as_intended' | 'planned' | 'not_planned' | 'need_detail'

// One report as the inbox shows it (InboxReportResponse in src/ava/api/report_models.py).
export interface InboxReport {
  report_id: string
  user_id: string
  kind: ReportKind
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
  replies: ReplyKey[] // the fixed replies that fit its kind
}

export interface Inbox {
  reports: InboxReport[]
  new_count: number
}

// '' is every kind, or every status.
export interface InboxFilter {
  kind: ReportKind | ''
  status: ReportStatus | ''
}

export interface ReportChange {
  status?: ReportStatus
  note?: string // '' clears it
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
  const inbox = await getJson<Inbox>('/api/admin/reports', { kind: filter.kind, status: filter.status })
  reportsState.newCount = inbox.new_count
  return inbox
}

// The badge's count, without the list: only the new ones are asked for.
export async function loadNewCount(): Promise<void> {
  await loadInbox({ kind: '', status: 'new' })
}

export async function changeReport(reportId: string, change: ReportChange): Promise<void> {
  await patchJson(`/api/admin/reports/${reportId}`, change)
}

export async function replyToReport(reportId: string, reply: ReplyKey): Promise<void> {
  await postJson(`/api/admin/reports/${reportId}/reply`, { reply })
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
