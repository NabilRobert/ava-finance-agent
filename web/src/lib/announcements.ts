// The admin's Pengumuman (D142): announcements to everyone, through /api/admin/announcements.
// The types mirror the contract Ava answers with (yosan-announcements-contract.md). The form's
// checks are here too, so the page and the tests share one set of limits; Ava checks them
// again. textFor is the one fallback rule for which language's text a reader gets: the bell
// uses it as well as the preview.
import { ApiError, deleteJson, getJson, postJson, putJson } from './api'
import { failureMessage } from './failure'
import { LANGS, type Lang } from './preferences'
import { i18n } from '@/i18n'

// small: the bell only. big and maintenance: also Telegram at once and WhatsApp with the next
// reply. maintenance also ends by itself at ends_at.
export const ANNOUNCEMENT_KINDS = ['small', 'big', 'maintenance'] as const
export type AnnouncementKind = (typeof ANNOUNCEMENT_KINDS)[number]
// ended: a maintenance one past its ends_at.
export type AnnouncementState = 'draft' | 'live' | 'ended' | 'taken_down'
const CHAT_KINDS: readonly AnnouncementKind[] = ['big', 'maintenance']

// As Ava's announcement checks: a title is one line, the body a short note.
export const MAX_TITLE_CHARS = 80
export const MAX_BODY_CHARS = 600

/** One language's words: plain text. */
export interface AnnouncementText {
  title: string
  body: string
}

/** Every language's words. Indonesian is required; null: not written, so the fallback applies. */
export interface AnnouncementTexts {
  id: AnnouncementText
  en: AnnouncementText | null
  ja: AnnouncementText | null
}

/** Counts of chat messages: all zeros for a draft or a small one. */
export interface AnnouncementTold {
  telegram: { sent: number; gone: number; waiting: number } // gone: the chat can't be reached
  whatsapp: { sent: number; waiting: number } // waiting: for the person's next message
}

/** One announcement as Ava answers it. */
export interface Announcement {
  announcement_id: string
  kind: AnnouncementKind
  texts: AnnouncementTexts
  ends_at: string | null // maintenance only: when it ends, ISO with a zone
  created_at: string
  updated_at: string // sent back with Publish, so an edit since the preview is noticed
  published_at: string | null // null while a draft
  taken_down_at: string | null // null unless taken down
  state: AnnouncementState
  told: AnnouncementTold
}

/** What Save sends: the same for a new draft and an edit. */
export interface AnnouncementBody {
  kind: AnnouncementKind
  texts: AnnouncementTexts
  ends_at: string | null // required for maintenance, null for the others
}

/** One reader language with at least one person: which text they read, and how many. */
export interface LanguageReach {
  language: Lang
  shown_in: Lang
  people: number
}

/** Where a draft would go if published now. */
export interface AnnouncementPreview {
  announcement: Announcement
  reach: { telegram: number; whatsapp: number } // people the chats would go to now; zeros for small
  languages: LanguageReach[]
}

export const isToldInChats = (kind: AnnouncementKind): boolean => CHAT_KINDS.includes(kind)

// A reader in ja gets ja, else en, else id; a reader in en gets en, else id.
const FALLBACKS: Record<Lang, readonly Lang[]> = { id: ['id'], en: ['en', 'id'], ja: ['ja', 'en', 'id'] }

export function languageShown(texts: AnnouncementTexts, lang: Lang): Lang {
  return FALLBACKS[lang].find((candidate) => texts[candidate] !== null) ?? 'id'
}

export function textFor(texts: AnnouncementTexts, lang: Lang): AnnouncementText {
  return texts[languageShown(texts, lang)] ?? texts.id
}

// The form's words in every language: blank English or Japanese is sent as null.
export interface AnnouncementDraft {
  kind: AnnouncementKind
  endsAt: string // a datetime-local value on this device's clock; '' while none is picked
  texts: Record<Lang, AnnouncementText>
}

export type TextProblem = 'empty' | 'too_long'
export interface TextProblems {
  title: TextProblem | null // null: nothing wrong
  body: TextProblem | null
}
export interface DraftProblems {
  isEndsAtMissing: boolean
  texts: Record<Lang, TextProblems>
}

// Counted in characters, as Ava counts them, not UTF-16 units.
export const lengthOf = (text: string): number => [...text.trim()].length
const isBlank = (text: AnnouncementText): boolean => text.title.trim() === '' && text.body.trim() === ''

function fieldProblem(text: string, limit: number, isRequired: boolean): TextProblem | null {
  if (lengthOf(text) > limit) return 'too_long'
  return isRequired && text.trim() === '' ? 'empty' : null
}

// Indonesian needs both. English or Japanese may be left blank, but once begun needs both too.
function textProblems(text: AnnouncementText, lang: Lang): TextProblems {
  const isRequired = lang === 'id' || !isBlank(text)
  return {
    title: fieldProblem(text.title, MAX_TITLE_CHARS, isRequired),
    body: fieldProblem(text.body, MAX_BODY_CHARS, isRequired),
  }
}

export function draftProblems(draft: AnnouncementDraft): DraftProblems {
  return {
    isEndsAtMissing: draft.kind === 'maintenance' && draft.endsAt === '',
    texts: {
      id: textProblems(draft.texts.id, 'id'),
      en: textProblems(draft.texts.en, 'en'),
      ja: textProblems(draft.texts.ja, 'ja'),
    },
  }
}

export const hasTextProblem = (problems: TextProblems): boolean => problems.title !== null || problems.body !== null

export function isDraftValid(problems: DraftProblems): boolean {
  return !problems.isEndsAtMissing && LANGS.every((lang) => !hasTextProblem(problems.texts[lang]))
}

const NO_TEXT: AnnouncementText = { title: '', body: '' }
const twoDigits = (value: number): string => String(value).padStart(2, '0')

// "2027-01-05T22:00": a moment as a datetime-local input shows it, on this device's clock.
export function inputFromMoment(iso: string): string {
  const moment = new Date(iso)
  const day = `${moment.getFullYear()}-${twoDigits(moment.getMonth() + 1)}-${twoDigits(moment.getDate())}`
  return `${day}T${twoDigits(moment.getHours())}:${twoDigits(moment.getMinutes())}`
}

// "2027-01-05T22:00" → "2027-01-05T22:00:00+07:00": the browser's zone at that moment, so a
// time picked in Jakarta or Tokyo means the moment the admin saw.
export function momentFromInput(value: string): string {
  const offsetMinutes = -new Date(value).getTimezoneOffset()
  const sign = offsetMinutes < 0 ? '-' : '+'
  const absolute = Math.abs(offsetMinutes)
  return `${value}:00${sign}${twoDigits(Math.floor(absolute / 60))}:${twoDigits(absolute % 60)}`
}

// A copy, so typing in the form never changes the list's announcement.
const editable = (text: AnnouncementText | null): AnnouncementText => ({ ...(text ?? NO_TEXT) })

// The form for a new announcement (null), or for the draft it edits.
export function draftFrom(announcement: Announcement | null): AnnouncementDraft {
  if (announcement === null)
    return { kind: 'small', endsAt: '', texts: { id: editable(null), en: editable(null), ja: editable(null) } }
  const { texts, ends_at } = announcement
  return {
    kind: announcement.kind,
    endsAt: ends_at ? inputFromMoment(ends_at) : '',
    texts: { id: editable(texts.id), en: editable(texts.en), ja: editable(texts.ja) },
  }
}

const trimmed = (text: AnnouncementText): AnnouncementText => ({ title: text.title.trim(), body: text.body.trim() })
const givenOrNull = (text: AnnouncementText): AnnouncementText | null => (isBlank(text) ? null : trimmed(text))

export function bodyFrom(draft: AnnouncementDraft): AnnouncementBody {
  return {
    kind: draft.kind,
    texts: { id: trimmed(draft.texts.id), en: givenOrNull(draft.texts.en), ja: givenOrNull(draft.texts.ja) },
    ends_at: draft.kind === 'maintenance' && draft.endsAt !== '' ? momentFromInput(draft.endsAt) : null,
  }
}

// Ava's refusals, each said in words (announcements.refusals.*), never as its code.
const REFUSALS = [
  'changed',
  'not_a_draft',
  'plans_off',
  'ends_at_past',
  'ends_at_required',
  'ends_at_not_allowed',
  'not_live',
] as const
export type AnnouncementRefusal = (typeof REFUSALS)[number]

export function refusalOf(error: unknown): AnnouncementRefusal | null {
  if (!(error instanceof ApiError)) return null
  return REFUSALS.find((refusal) => refusal === error.reason) ?? null
}

export function announcementFailure(error: unknown): string {
  const refusal = refusalOf(error)
  return refusal ? i18n.global.t(`announcements.refusals.${refusal}`) : failureMessage(error)
}

const BASE = '/api/admin/announcements'

export async function loadAnnouncements(): Promise<Announcement[]> {
  return (await getJson<{ items: Announcement[] }>(BASE)).items
}

export const createAnnouncement = (body: AnnouncementBody): Promise<Announcement> => postJson<Announcement>(BASE, body)

export const updateAnnouncement = (announcementId: string, body: AnnouncementBody): Promise<Announcement> =>
  putJson<Announcement>(`${BASE}/${announcementId}`, body)

export const deleteAnnouncement = (announcementId: string): Promise<{ status: 'deleted' }> =>
  deleteJson<{ status: 'deleted' }>(`${BASE}/${announcementId}`)

export const previewOf = (announcementId: string): Promise<AnnouncementPreview> =>
  getJson<AnnouncementPreview>(`${BASE}/${announcementId}/preview`)

export const publishAnnouncement = (announcementId: string, updatedAt: string): Promise<Announcement> =>
  postJson<Announcement>(`${BASE}/${announcementId}/publish`, { updated_at: updatedAt })

export const takeDownAnnouncement = (announcementId: string): Promise<Announcement> =>
  postJson<Announcement>(`${BASE}/${announcementId}/take-down`)
