// The kind text on the web (bug 251): when Ava marks the done event, the answer is shown once,
// as Ava cut it, with no thumbs, live and when the thread is read back. An answer whose
// stream ends with no done event gets no thumbs, and an unmarked answer keeps them.
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { useChat } from '@/lib/chat'
import { type ChatMessage, turnFromMessage } from '@/lib/chatThread'
import type { AnswerEvent } from '@/lib/types'
import ChatTurn from '@/components/ask/ChatTurn.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  ask: vi.fn(),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const KIND_TEXT = 'Aku ikut sedih mendengarnya.\n1. Hubungi 119 ext 8.'

async function* streamOf(...events: AnswerEvent[]): AsyncGenerator<AnswerEvent> {
  yield* events
}

function kept(fields: Partial<ChatMessage> = {}): ChatMessage {
  return {
    message_id: 'm1',
    kind: 'question',
    channel: 'web',
    created_at: '2026-12-30T02:12:00Z',
    request_id: 'r1',
    draft_id: null,
    outcome: null,
    entry_id: null,
    receipts: [],
    text: 'semuanya terasa berat',
    answer: KIND_TEXT,
    ...fields,
  }
}

async function answeredWith(...events: AnswerEvent[]) {
  vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
  vi.mocked(api.ask).mockResolvedValue(streamOf(...events))
  const chat = useChat(() => null)
  await chat.send('semuanya terasa berat', [])
  const turn = chat.turns.value.at(-1)
  if (!turn) throw new Error('no turn was shown')
  return { turn, view: mount(ChatTurn, { props: { turn, businessId: null } }) }
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(api.getJson).mockResolvedValue({ messages: [] })
})

describe('the kind text', () => {
  it('marked by Ava shows once, as cut, with no thumbs', async () => {
    const twice = `${KIND_TEXT}\n\n${KIND_TEXT}`
    const done: AnswerEvent = { type: 'done', request_id: 'r1', answer: KIND_TEXT, is_kind_text: true }
    const { turn, view } = await answeredWith({ text: twice }, done)
    expect(turn.answer).toBe(KIND_TEXT)
    expect(view.find('[data-test=answer-rating]').exists()).toBe(false)
  })

  it('read back from the thread shows no thumbs', () => {
    const view = mount(ChatTurn, {
      props: { turn: turnFromMessage(1, kept({ is_kind_text: true })), businessId: null },
    })
    expect(view.find('[data-test=answer-rating]').exists()).toBe(false)
  })

  it('leaves an unmarked answer its thumbs, as from an older Ava', async () => {
    const { view } = await answeredWith({ text: 'Rp57.000' }, { type: 'done', request_id: 'r2' })
    expect(view.find('[data-test=answer-rating]').exists()).toBe(true)
  })

  it('gives no thumbs to an answer whose stream ends with no done event', async () => {
    const { view } = await answeredWith({ text: 'Pengeluaranmu ' })
    expect(view.find('[data-test=answer-rating]').exists()).toBe(false)
  })
})
