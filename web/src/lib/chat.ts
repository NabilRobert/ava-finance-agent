// The Ask conversation: one message can be a question or an entry, "sama saja". Each
// message is first read as an entry (Ava's rules, no model); if it isn't one, it's asked
// as a question and the answer streams in. Files sent with an entry become its receipts
// once it is saved. Nothing of the conversation is kept after the page closes.
import { reactive, ref } from 'vue'
import { i18n } from '@/i18n'
import type { NoteKind } from '@/components/NoteBox.vue'
import { ask, postForm, postJson } from './api'
import { failureMessage } from './failure'
import type { Draft, SavedEntry } from './types'

export interface ChatTurn {
  id: number
  text: string
  askedAt: string // "09.12"
  files: File[]
  answer: string
  refusal: string // Ava's reason, when it won't answer
  problem: string
  note: { kind: NoteKind; text: string } | null
  draft: Draft | null
  savedName: string
  isDone: boolean
}

const NOTES: Record<string, { kind: NoteKind; key: string }> = {
  sensitive_number: { kind: 'lock', key: 'add.sensitive' },
  unreadable: { kind: 'alert', key: 'add.unreadable' },
}

function newTurn(id: number, text: string, files: File[]): ChatTurn {
  const askedAt = new Date().toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' })
  return {
    id,
    text,
    askedAt,
    files,
    answer: '',
    refusal: '',
    problem: '',
    note: null,
    draft: null,
    savedName: '',
    isDone: false,
  }
}

async function streamAnswer(turn: ChatTurn, businessId: string | null): Promise<void> {
  const { t } = i18n.global
  for await (const event of await ask(turn.text, businessId)) {
    if (event.text) turn.answer += event.text
    if (event.status === 'refused') turn.refusal = event.reason ?? ''
    if (event.type === 'error') turn.problem = t('ask.failed')
  }
}

// Read as an entry first; true when it was one (a draft, or a note saying why not).
async function readAsEntry(turn: ChatTurn, businessId: string | null): Promise<boolean> {
  const draft = await postJson<Draft>('/api/entries/drafts', { text: turn.text, business_id: businessId })
  if (draft.status === 'draft' || draft.status === 'choose_amount') {
    turn.draft = draft
    return true
  }
  const note = NOTES[draft.status]
  if (note) turn.note = { kind: note.kind, text: i18n.global.t(note.key) }
  return Boolean(note)
}

async function attachAll(entry: SavedEntry, files: File[], businessId: string | null): Promise<void> {
  for (const file of files) {
    const form = new FormData()
    form.append('entry', JSON.stringify({ ...entry, business_id: businessId }))
    form.append('file', file)
    await postForm('/api/attachments', form)
  }
}

export function useChat(businessId: () => string | null) {
  const turns = ref<ChatTurn[]>([])
  const isBusy = ref(false)
  let nextId = 1

  async function send(text: string, files: File[]): Promise<void> {
    const turn = reactive(newTurn(nextId++, text, files))
    turns.value.push(turn)
    isBusy.value = true
    try {
      const wasEntry = await readAsEntry(turn, businessId())
      if (!wasEntry && files.length) turn.note = { kind: 'alert', text: i18n.global.t('ask.filesNeedEntry') }
      else if (!wasEntry) await streamAnswer(turn, businessId())
    } catch (error) {
      turn.problem = failureMessage(error)
    } finally {
      turn.isDone = true
      isBusy.value = false
    }
  }

  async function saved(turn: ChatTurn, entry: SavedEntry): Promise<void> {
    turn.draft = null
    turn.savedName = entry.transaction_name
    try {
      await attachAll(entry, turn.files, businessId())
    } catch {
      turn.problem = i18n.global.t('add.receiptRefused')
    }
  }

  return { turns, isBusy, send, saved, reset: () => (turns.value = []) }
}
