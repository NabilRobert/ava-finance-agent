// The bell (D142): a person's own notices and the admin's live announcements from Ava, and the
// newest "What's new" release as one
// item, so the bell and What's new never ask about the same release twice. The release counts
// as read once this browser has shown it (preferences' seenRelease), however it was opened.
// A notice is a kind and its values: the words are in i18n/*/bell.ts, filled here. Shown to
// everyone let in, plans on or off, so the launch can be announced before the start. Loading
// never breaks the page: on a failure the bell shows without a count, and the panel says so.
import { reactive } from 'vue'
import { getJson, postJson } from './api'
import type { AnnouncementKind, AnnouncementTexts } from './announcements'
import { i18n } from '@/i18n'
import { shownNameLine } from './shownNames'
import { lengthText } from './plan'
import { fullDate } from './dates'
import { LOCALES, seenRelease, type Lang } from './preferences'
import { LATEST, whatsNew } from './whatsNew'

export const NOTICE_KINDS = [
  'payment_approved',
  'payment_rejected',
  'payment_undone',
  'payment_returned',
  'proof_waiting',
  'plan_ends_soon',
  'plan_ends_today',
  'plan_extra_day',
  'plan_freezes_tomorrow',
  'plan_deletion_soon',
  'plan_started',
  'plan_active_again',
] as const // as Ava's NoticeKind (src/ava/bell/kinds.py)
export type NoticeKind = (typeof NOTICE_KINDS)[number]
export type NoticeValue = string | number | boolean | null

// Who sent a proof, as the admin may see them (BellPayerResponse in src/ava/api/bell.py).
// The four names of Ava's one rule (people/shown_names.py).
export interface BellPayer {
  tag: string
  yosan_username: string | null // null before they accepted v11, or not chosen yet
  display_name: string | null // Telegram's name; null when their agreement hides it, or none
  telegram_username: string | null // null when hidden, or their Telegram has no @name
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

// One of the admin's live announcements (BellAnnouncementResponse); the reader's text is
// picked by lib/announcements.ts: textFor.
export interface BellAnnouncement {
  announcement_id: string
  kind: AnnouncementKind
  texts: AnnouncementTexts
  published_at: string
  ends_at: string | null // maintenance only
  is_read: boolean
}

interface BellAnswer {
  notices: BellNotice[]
  announcements: BellAnnouncement[]
  unread: number // of both, also older ones than the lists show
}

// The page each kind leads to, by route name (lib/pages.ts).
export const NOTICE_PAGES: Record<NoticeKind, string> = {
  payment_approved: 'plan',
  payment_rejected: 'plan',
  payment_undone: 'plan',
  payment_returned: 'plan',
  proof_waiting: 'payments',
  plan_ends_soon: 'plan',
  plan_ends_today: 'plan',
  plan_extra_day: 'plan',
  plan_freezes_tomorrow: 'plan',
  plan_deletion_soon: 'plan',
  plan_started: 'plan',
  plan_active_again: 'plan',
}
export const MOST_SHOWN_COUNT = 9 // more reads "9+", as a badge has room for two characters

export const bell = reactive({
  isOn: false, // this person is let in: AppShell sets it
  notices: [] as BellNotice[],
  announcements: [] as BellAnnouncement[],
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
    bell.announcements = answer.announcements
    bell.unread = answer.unread
    bell.hasFailed = false
  } catch {
    bell.hasFailed = true // a nicety: the header stays as it is
  } finally {
    bell.isLoaded = true
  }
}

// The newest time the panel shows, of the notices and the announcements; null when it shows none.
function newestShown(): string | null {
  const times = [bell.notices[0]?.created_at, bell.announcements[0]?.published_at]
  const shown = times.filter((time): time is string => time !== undefined)
  if (shown.length === 0) return null
  return shown.reduce((newest, time) => (Date.parse(time) > Date.parse(newest) ? time : newest))
}

// Opening marks read only what the panel shows: Ava gets the newest item's time, so one that
// arrived since the load stays unread for next time. The dots stay while it is open.
export function openBell(): void {
  bell.isOpen = true
  const newest = newestShown()
  if (newest === null || bell.unread === 0) return
  bell.unread = 0
  void postJson('/api/bell/seen', { up_to: newest }).catch(() => loadBell())
}

export function closeBell(): void {
  bell.isOpen = false
  bell.notices = bell.notices.map((notice) => ({ ...notice, is_read: true }))
  bell.announcements = bell.announcements.map((item) => ({ ...item, is_read: true }))
}

// The dates a notice may carry, each shown in full. Ava works out the freeze and the deletion
// (D160), so the web never repeats that rule.
const DATE_VALUES = ['first_day', 'ends_on', 'frozen_on', 'deleted_on', 'returned_on'] as const

// The values a kind's words are filled with: dates in full, a length as Paket says it ("1 tahun"),
// the payer as the admin sees them, or "Seseorang" once their account is gone.
export function wordsValues(notice: BellNotice, lang: Lang): Record<string, string> {
  const filled: Record<string, string> = {}
  for (const [key, value] of Object.entries(notice.values)) {
    if (value !== null) filled[key] = String(value)
  }
  for (const key of DATE_VALUES) {
    const value = notice.values[key]
    if (typeof value === 'string') filled[key] = fullDate(lang, value)
  }
  const months = notice.values.months
  if (typeof months === 'number') filled.length = lengthText(months)
  if (notice.kind === 'proof_waiting') {
    // The admin pages' one name rule (D144), as Pembayaran names the same person.
    filled.who = notice.payer ? shownNameLine(notice.payer) : i18n.global.t('bell.someone')
  }
  return filled
}

// What a notice says under its title. A payment turned down or undone while the account is frozen
// carries the new deletion day (D160), which its own words follow with.
export function noteText(notice: BellNotice, lang: Lang): string {
  const values = wordsValues(notice, lang)
  const note = i18n.global.t(`bell.kinds.${notice.kind}.note`, values)
  const isRefused = notice.kind === 'payment_rejected' || notice.kind === 'payment_undone'
  if (!isRefused || !notice.values.deleted_on) return note
  return `${note} ${i18n.global.t('bell.still_frozen', values)}`
}

// "28 Des": when the notice came, on this device's clock.
export function shortWhen(lang: Lang, iso: string): string {
  return new Intl.DateTimeFormat(LOCALES[lang], { day: 'numeric', month: 'short' }).format(new Date(iso))
}
