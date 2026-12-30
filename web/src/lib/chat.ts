// The Ask conversation (D37): the person's thread in this scope, the same one Telegram
// shows, kept by Ava on the server. One message can be a question or an entry, "sama
// saja": it's first read as an entry (Ava's rules, no model); if it isn't one, it's asked
// and the answer streams in. Files sent with an entry become its receipts once it's
// saved. The page asks for new exchanges every few seconds while it's in view, so a
// message sent on Telegram shows up here too.
import { type Ref, reactive, ref } from 'vue'
import { i18n } from '@/i18n'
import { ApiError, ask, getJson, postJson } from './api'
import { catchUpOnUnpaid } from './ownPlan'
import { catchUpOnFreeze } from './session'
import {
  type ChatMessage,
  type ChatTurn,
  isSameExchange,
  newTurn,
  noteFor,
  type Rating,
  turnFromMessage,
} from './chatThread'
import { failureMessage, savedReceiptMessage } from './failure'
import { attachReceipts } from './receipts'
import type { AnswerEvent, Draft, SavedEntry } from './types'

export type { ChatTurn } from './chatThread'

export const POLL_INTERVAL_MS = 5000 // D37: up to 5 s for a Telegram message to show here

// What one Ask page holds: its turns, and where in the server's thread it is.
interface Chat {
  businessId: () => string | null
  turns: Ref<ChatTurn[]>
  isBusy: Ref<boolean>
  isLoading: Ref<boolean> // the thread is on its way: a visit, or a new scope
  problem: Ref<string>
  nextId: number
  lastMessageId: string | null // the newest kept exchange this page has seen
}

// A failed answer: the provider's spend limit (D115) is a refusal with its own words; any
// other error is the usual "couldn't answer".
function noteFailure(turn: ChatTurn, reason: string | undefined): void {
  if (reason) turn.refusal = reason
  else turn.problem = i18n.global.t('ask.failed')
}

async function streamAnswer(turn: ChatTurn, businessId: string | null): Promise<void> {
  for await (const event of await ask(turn.text, businessId)) {
    if (event.text) turn.answer += event.text
    if (event.status === 'refused') {
      turn.refusal = event.reason ?? ''
      turn.backOn = event.back_on ?? ''
      catchUpOnFreeze(turn.refusal)
      catchUpOnUnpaid(turn.refusal)
    }
    if (event.type === 'error') noteFailure(turn, event.reason)
    if (event.type === 'done') takeDone(turn, event)
  }
}

// The final event. The kind text is shown once, as Ava cut it, and with no thumbs (bug 251);
// an answer that never ends with this event has no request id, so no thumbs either.
function takeDone(turn: ChatTurn, event: AnswerEvent): void {
  turn.requestId = event.request_id ?? null
  turn.entryCount = event.entry_count ?? 0
  if (!event.is_kind_text) return
  turn.answer = event.answer ?? turn.answer
  turn.isKindText = true
}

// Read as an entry first; true when it was one (a draft, or a note saying why not).
async function readAsEntry(turn: ChatTurn, businessId: string | null): Promise<boolean> {
  const draft = await postJson<Draft>('/api/entries/drafts', { text: turn.text, business_id: businessId })
  const isDraft = draft.status === 'draft' || draft.status === 'choose_amount'
  turn.note = isDraft ? null : noteFor(draft.status, turn.text)
  if (!isDraft && !turn.note) return false
  turn.kind = 'entry'
  turn.kindLine = draft.kind_line ?? ''
  turn.draft = isDraft ? draft : null
  turn.draftId = draft.draft_id ?? null
  turn.requestId = draft.request_id ?? null
  return true
}

function addTurn(chat: Chat, turn: ChatTurn): ChatTurn {
  const shown = reactive(turn)
  chat.turns.value.push(shown)
  return shown
}

async function fetchThread(chat: Chat, after: string | null): Promise<ChatMessage[]> {
  const query = { business_id: chat.businessId(), after }
  return (await getJson<{ messages: ChatMessage[] }>('/api/chat', query)).messages
}

// The thread from the server, replacing what the page showed (a visit, or a new scope).
// The old scope's turns go at once, so the page shows the thread placeholder, not the
// last scope's messages or the "nothing here yet" welcome, until the thread arrives.
async function load(chat: Chat): Promise<void> {
  chat.problem.value = ''
  chat.turns.value = []
  chat.isLoading.value = true
  try {
    const messages = await fetchThread(chat, null)
    chat.turns.value = messages.map((message) => reactive(turnFromMessage(chat.nextId++, message)))
    chat.lastMessageId = messages[messages.length - 1]?.message_id ?? null
  } catch (error) {
    chat.problem.value = failureMessage(error)
  } finally {
    chat.isLoading.value = false
  }
}

// New exchanges since the last one seen: from Telegram, or this tab's own once kept.
async function catchUp(chat: Chat): Promise<void> {
  if (chat.isBusy.value) return // the turn being written isn't kept yet
  if (chat.isLoading.value) return // the load brings the whole thread; a poll now would repeat it
  const messages = await fetchThread(chat, chat.lastMessageId)
  for (const message of messages) {
    const own = chat.turns.value.find((turn) => isSameExchange(turn, message))
    if (own) {
      own.messageId = message.message_id
      own.receipts = message.receipts
    } else {
      addTurn(chat, turnFromMessage(chat.nextId++, message))
    }
  }
  chat.lastMessageId = messages[messages.length - 1]?.message_id ?? chat.lastMessageId
}

async function send(chat: Chat, text: string, files: File[]): Promise<void> {
  const turn = addTurn(chat, newTurn(chat.nextId++, text, files))
  chat.isBusy.value = true
  try {
    const wasEntry = await readAsEntry(turn, chat.businessId())
    if (!wasEntry && files.length) turn.note = { kind: 'alert', text: i18n.global.t('ask.filesNeedEntry') }
    else if (!wasEntry) await streamAnswer(turn, chat.businessId())
  } catch (error) {
    turn.problem = failureMessage(error)
  } finally {
    turn.isDone = true
    chat.isBusy.value = false
  }
  await catchUp(chat).catch(() => undefined) // the next poll tries again
}

// "Coba lagi" on a turn Yosan couldn't answer: the failed turn goes and the same question,
// with its files, is asked again as a new turn.
function retry(chat: Chat, turn: ChatTurn): Promise<void> {
  chat.turns.value = chat.turns.value.filter((shown) => shown.id !== turn.id)
  return send(chat, turn.text, turn.files)
}

async function saved(chat: Chat, turn: ChatTurn, entry: SavedEntry): Promise<void> {
  turn.draft = null
  turn.savedName = entry.transaction_name
  try {
    await attachReceipts(entry, turn.files, chat.businessId())
  } catch (error) {
    turn.problem = savedReceiptMessage(error)
  }
}

function discarded(turn: ChatTurn): void {
  turn.draft = null
  turn.isDiscarded = true
}

const NOT_FOUND = 404 // Yosan has no answered question of theirs with that id

// A thumb on an answer (A7): shown at once, and taken back if Yosan didn't keep it. A 404 means
// Yosan has no such answer of theirs any more, so the page doesn't ask them to try again.
async function rate(chat: Chat, turn: ChatTurn, rating: Rating): Promise<void> {
  if (!turn.requestId) return
  const before = turn.rating
  turn.rating = rating
  turn.ratingProblem = null
  try {
    await postJson(`/api/questions/${turn.requestId}/feedback`, { rating, business_id: chat.businessId() })
  } catch (error) {
    turn.rating = before
    turn.ratingProblem = error instanceof ApiError && error.status === NOT_FOUND ? 'gone' : 'unsaved'
  }
}

// "Topik baru": a marker in the thread; Ava remembers nothing from before it.
async function startTopic(chat: Chat): Promise<void> {
  try {
    await postJson('/api/chat/topics', { business_id: chat.businessId() })
    await catchUp(chat)
  } catch (error) {
    chat.problem.value = failureMessage(error)
  }
}

// Asks for new exchanges every few seconds while the page is in view, and on coming back
// to it. A failed poll is quiet: the next one tries again. Returns the stop.
function follow(chat: Chat): () => void {
  const poll = (): void => {
    if (document.visibilityState === 'visible') void catchUp(chat).catch(() => undefined)
  }
  const timer = window.setInterval(poll, POLL_INTERVAL_MS)
  document.addEventListener('visibilitychange', poll)
  return () => {
    window.clearInterval(timer)
    document.removeEventListener('visibilitychange', poll)
  }
}

export function useChat(businessId: () => string | null) {
  const chat: Chat = {
    businessId,
    turns: ref([]),
    isBusy: ref(false),
    isLoading: ref(false),
    problem: ref(''),
    nextId: 1,
    lastMessageId: null,
  }
  return {
    turns: chat.turns,
    isBusy: chat.isBusy,
    isLoading: chat.isLoading,
    problem: chat.problem,
    load: () => load(chat),
    catchUp: () => catchUp(chat),
    send: (text: string, files: File[]) => send(chat, text, files),
    retry: (turn: ChatTurn) => retry(chat, turn),
    saved: (turn: ChatTurn, entry: SavedEntry) => saved(chat, turn, entry),
    discarded,
    rate: (turn: ChatTurn, rating: Rating) => rate(chat, turn, rating),
    startTopic: () => startTopic(chat),
    follow: () => follow(chat),
  }
}
