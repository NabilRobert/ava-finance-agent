// The Ask thread as the page shows it (D37). Ava keeps one thread per person and scope,
// shared with Telegram; this turns its exchanges into the page's turns, groups them by day
// for Riwayat, and tells which kept exchange a turn sent from this tab became.
import type { NoteKind } from '@/components/ui/NoteBox.vue'
import { i18n } from '@/i18n'
import { nameWaitNote } from './nameQuestion'
import { LOCALES } from './preferences'
import type { Draft, Receipt } from './types'

export type ChatKind = 'question' | 'entry' | 'topic'
export type DraftOutcome = 'pending' | 'saved' | 'discarded'
export type Rating = 'up' | 'down' // a thumb on an answer (A7)
// Why the last thumb wasn't kept: it didn't reach Yosan (trying again may work), or Yosan has
// no such answer of theirs any more (trying again can't; bug 150).
export type RatingProblem = 'unsaved' | 'gone'

// One exchange as Ava keeps it: the person's message and her reply, or a topic marker.
export interface ChatMessage {
  message_id: string
  kind: ChatKind
  channel: 'telegram' | 'web' | 'whatsapp'
  created_at: string
  request_id: string | null
  draft_id: string | null
  outcome: DraftOutcome | null
  entry_id: string | null
  receipts: Receipt[]
  text?: string
  answer?: string // a question's answer, as the person saw it
  entry_count?: number // how many entries that answer's totals cover; absent on older ones
  reply?: Draft // an entry's draft, or the note saying why there's none
  rating?: Rating | null // the person's thumb on a question's answer
  is_kind_text?: boolean // the answer is the kind text (bug 251); absent from older Ava
}

export interface ChatTurn {
  id: number
  messageId: string | null // null until Ava has kept it
  kind: ChatKind
  channel: 'telegram' | 'web' | 'whatsapp'
  day: string // "2026-12-06", in this browser's time zone
  text: string
  askedAt: string // "09.12"
  files: File[] // sent from this tab
  receipts: Receipt[] // kept with the saved entry
  answer: string
  kindLine: string // D156: the kind line shown above an entry's draft; '' for none, and never kept
  isKindText: boolean // the answer is the kind text: shown once, with no thumbs (bug 251)
  entryCount: number // how many entries the answer's totals cover; 0 when it searched none
  refusal: string // Ava's reason, when she won't answer
  backOn: string // a plan's refusal: the day the questions come back (D129); '' otherwise
  problem: string
  note: { kind: NoteKind; text: string } | null
  draft: Draft | null
  savedName: string
  isDiscarded: boolean
  requestId: string | null
  draftId: string | null
  isDone: boolean
  rating: Rating | null
  ratingProblem: RatingProblem | null // null: the last thumb was kept, or none was sent
}

export interface HistoryDay {
  day: string
  turns: ChatTurn[]
}

const NOTES: Record<string, { kind: NoteKind; key: string }> = {
  sensitive_number: { kind: 'lock', key: 'add.sensitive' },
  unreadable: { kind: 'alert', key: 'add.unreadable' },
}
const DRAFT_STATUSES = new Set(['draft', 'choose_amount'])

// The note shown in place of a draft, live or reloaded alike. `typed` is the person's own
// message: a bare amount's question (D112) quotes it, so a reload asks the same words.
export function noteFor(status: string, typed: string): ChatTurn['note'] {
  const waiting = nameWaitNote(status, typed)
  if (waiting) return waiting
  const note = NOTES[status]
  return note ? { kind: note.kind, text: i18n.global.t(note.key) } : null
}

function dayOf(at: Date): string {
  const month = String(at.getMonth() + 1).padStart(2, '0')
  const day = String(at.getDate()).padStart(2, '0')
  return `${at.getFullYear()}-${month}-${day}`
}

function clockOf(at: Date): string {
  return at.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' })
}

export function newTurn(id: number, text: string, files: File[], kind: ChatKind = 'question'): ChatTurn {
  const now = new Date()
  return {
    id,
    messageId: null,
    kind,
    channel: 'web',
    day: dayOf(now),
    text,
    askedAt: clockOf(now),
    files,
    receipts: [],
    answer: '',
    kindLine: '',
    isKindText: false,
    entryCount: 0,
    refusal: '',
    backOn: '',
    problem: '',
    note: null,
    draft: null,
    savedName: '',
    isDiscarded: false,
    requestId: null,
    draftId: null,
    isDone: false,
    rating: null,
    ratingProblem: null,
  }
}

// What became of an entry's draft: still to save, saved, turned down, or a note instead.
function withEntryReply(turn: ChatTurn, message: ChatMessage): void {
  const reply = message.reply
  if (!reply) return
  if (!DRAFT_STATUSES.has(reply.status)) {
    turn.note = noteFor(reply.status, message.text ?? '')
    return
  }
  if (message.outcome === 'pending') turn.draft = reply
  if (message.outcome === 'saved') turn.savedName = reply.transaction_name ?? ''
  turn.isDiscarded = message.outcome === 'discarded'
}

// A message refused for a card or account number is kept without its words, only the refusal
// (bug hunt 112), so the thread says what stood there instead of showing an empty bubble.
function shownText(message: ChatMessage): string {
  if (message.text !== undefined) return message.text
  const isRefusedNumber = message.kind === 'entry' && message.reply?.status === 'sensitive_number'
  return isRefusedNumber ? i18n.global.t('ask.numberNotKept') : ''
}

export function turnFromMessage(id: number, message: ChatMessage): ChatTurn {
  const at = new Date(message.created_at)
  const turn: ChatTurn = {
    ...newTurn(id, shownText(message), [], message.kind),
    messageId: message.message_id,
    channel: message.channel,
    day: dayOf(at),
    askedAt: clockOf(at),
    receipts: message.receipts,
    answer: message.answer ?? '',
    entryCount: message.entry_count ?? 0,
    requestId: message.request_id,
    draftId: message.draft_id,
    isDone: true,
    rating: message.rating ?? null,
    isKindText: message.is_kind_text ?? false,
  }
  if (message.kind === 'entry') withEntryReply(turn, message)
  return turn
}

// Whether a kept exchange is this turn, sent from this tab: same request or same draft.
export function isSameExchange(turn: ChatTurn, message: ChatMessage): boolean {
  if (turn.messageId) return turn.messageId === message.message_id
  if (message.request_id && turn.requestId === message.request_id) return true
  return Boolean(message.draft_id && turn.draftId === message.draft_id)
}

// Riwayat: the thread's messages by day, newest day first; topic markers left out.
export function historyByDay(turns: ChatTurn[]): HistoryDay[] {
  const days: HistoryDay[] = []
  for (const turn of turns) {
    if (turn.kind === 'topic') continue
    const last = days[days.length - 1]
    if (last?.day === turn.day) last.turns.push(turn)
    else days.push({ day: turn.day, turns: [turn] })
  }
  return days.reverse()
}

// "Hari ini", "Kemarin", or "5 Des".
export function dayLabel(day: string, today: Date = new Date()): string {
  const { t, locale } = i18n.global
  const yesterday = new Date(today)
  yesterday.setDate(today.getDate() - 1)
  if (day === dayOf(today)) return t('ask.today')
  if (day === dayOf(yesterday)) return t('ask.yesterday')
  const [year = 0, month = 1, date = 1] = day.split('-').map(Number)
  const format = { day: 'numeric', month: 'short' } as const
  return new Date(year, month - 1, date).toLocaleDateString(LOCALES[locale.value], format)
}
