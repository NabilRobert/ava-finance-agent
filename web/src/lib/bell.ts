// The bell (D142): a person's own notices from Ava, and the newest "What's new" release as one
// item, so the bell and What's new never ask about the same release twice. The release counts
// as read once this browser has shown it (preferences' seenRelease), however it was opened.
// A notice is a kind and its values: the words are in i18n/*/bell.ts, filled here. Shown only
// while plans are on (/api/me's `plans`): Ava answers 404 until then. Loading never breaks the
// page: on a failure the bell shows without a count, and the panel says so.
import { reactive } from 'vue'
import { getJson, postJson } from './api'
import { whoIs } from './payments'
import { fullDate } from './dates'
import { LOCALES, seenRelease, type Lang } from './preferences'
import { LATEST, whatsNew } from './whatsNew'

export const NOTICE_KINDS = [
  'payment_approved',
  'payment_rejected',
  'payment_undone',
  'proof_waiting',
  'plan_ends_soon',
  'plan_ends_today',
  'plan_ended',
  'username_needed',
] as const // as Ava's NoticeKind (src/ava/bell/kinds.py)
export type NoticeKind = (typeof NOTICE_KINDS)[number]
export type NoticeValue = string | number | boolean | null

// Who sent a proof, as the admin may see them (BellPayerResponse in src/ava/api/bell.py).
export interface BellPayer {
  tag: string
  display_name: string | null // null when their agreement hides it, or they have none
  username: string | null // null when hidden, or their Telegram has no @name
}

// One notice (BellNoticeResponse).
export interface BellNotice {
  notice_id: string
  kind: NoticeKind
  values: Record<string, NoticeValue>
  created_at: string
  is_read: boolean
  payer: BellPayer | null // proof_waiting only
}

interface BellAnswer {
  notices: BellNotice[]
  unread: number
}

// The page each kind leads to, by route name (lib/pages.ts).
export const NOTICE_PAGES: Record<NoticeKind, string> = {
  payment_approved: 'plan',
  payment_rejected: 'plan',
  payment_undone: 'plan',
  proof_waiting: 'payments',
  plan_ends_soon: 'plan',
  plan_ends_today: 'plan',
  plan_ended: 'plan',
  username_needed: 'account',
}
// Gratis starts the day after the 3 days' grace that follow the last paid day (D129).
const DAYS_UNTIL_GRATIS = 4
export const MOST_SHOWN_COUNT = 9 // more reads "9+", as a badge has room for two characters

export const bell = reactive({
  isOn: false, // plans are on and this person is let in: AppShell sets it
  notices: [] as BellNotice[],
  unread: 0,
  isLoaded: false,
  hasFailed: false, // the last load failed: no count, and the panel says so
  isOpen: false,
})

// Whether this browser hasn't shown the newest release yet; read again as What's new closes.
export function isReleaseUnread(): boolean {
  return !whatsNew.isOpen && seenRelease() !== LATEST.id
}

// Unread notices, plus the release; null when the bell couldn't load.
export function unreadCount(): number | null {
  if (bell.hasFailed) return null
  return bell.unread + (isReleaseUnread() ? 1 : 0)
}

export function countLabel(count: number): string {
  return count > MOST_SHOWN_COUNT ? `${MOST_SHOWN_COUNT}+` : String(count)
}

export async function loadBell(): Promise<void> {
  try {
    const answer = await getJson<BellAnswer>('/api/bell')
    bell.notices = answer.notices
    bell.unread = answer.unread
    bell.hasFailed = false
  } catch {
    bell.hasFailed = true // a nicety: the header stays as it is
  } finally {
    bell.isLoaded = true
  }
}

// Opening marks read only what the panel shows: Ava gets the newest notice's time, so one
// that arrived since the load stays unread for next time. The dots stay while it is open.
export function openBell(): void {
  bell.isOpen = true
  const newest = bell.notices[0]
  if (!newest || bell.unread === 0) return
  bell.unread = 0
  void postJson('/api/bell/seen', { up_to: newest.created_at }).catch(() => loadBell())
}

export function closeBell(): void {
  bell.isOpen = false
  bell.notices = bell.notices.map((notice) => ({ ...notice, is_read: true }))
}

// The values a kind's words are filled with: dates in full, the payer as the admin sees them.
export function wordsValues(notice: BellNotice, lang: Lang): Record<string, string> {
  const filled: Record<string, string> = {}
  for (const [key, value] of Object.entries(notice.values)) {
    if (value !== null) filled[key] = String(value)
  }
  const endsOn = notice.values.ends_on
  if (typeof endsOn === 'string') {
    filled.ends_on = fullDate(lang, endsOn)
    filled.gratis_on = fullDate(lang, daysAfter(endsOn, DAYS_UNTIL_GRATIS))
  }
  if (notice.payer) filled.who = whoIs(notice.payer) // the Pembayaran list's own rule
  return filled
}

function daysAfter(isoDate: string, days: number): string {
  const [year = 0, month = 1, day = 1] = isoDate.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + days)).toISOString().slice(0, 10)
}

// "28 Des": when the notice came, on this device's clock.
export function shortWhen(lang: Lang, iso: string): string {
  return new Intl.DateTimeFormat(LOCALES[lang], { day: 'numeric', month: 'short' }).format(new Date(iso))
}
