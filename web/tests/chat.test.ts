import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { i18n } from '@/i18n'
import { useChat } from '@/lib/chat'
import { type ChatMessage, dayLabel, historyByDay, turnFromMessage } from '@/lib/chatThread'
import type { AnswerEvent, Draft } from '@/lib/types'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  ask: vi.fn(),
  getJson: vi.fn(),
  postJson: vi.fn(),
  postForm: vi.fn(),
}))

const DRAFT: Draft = {
  status: 'draft',
  draft_id: 'd1',
  transaction_name: 'Nasi goreng',
  amount_minor: 25000,
  currency: 'IDR',
  direction: 'spending',
}

async function* streamOf(...events: AnswerEvent[]): AsyncGenerator<AnswerEvent> {
  yield* events
}

function kept(fields: Partial<ChatMessage>): ChatMessage {
  return {
    message_id: 'm1',
    kind: 'question',
    channel: 'web',
    created_at: '2026-12-06T02:12:00Z',
    request_id: null,
    draft_id: null,
    outcome: null,
    entry_id: null,
    receipts: [],
    ...fields,
  }
}

function threadOf(...messages: ChatMessage[]): { messages: ChatMessage[] } {
  return { messages }
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(api.getJson).mockResolvedValue(threadOf())
})

describe('a message in Ask', () => {
  it('that reads as an entry becomes a draft and is not asked', async () => {
    vi.mocked(api.postJson).mockResolvedValue(DRAFT)
    const chat = useChat(() => null)
    await chat.send('nasi goreng 25rb', [])
    expect(chat.turns.value[0]?.draft).toEqual(DRAFT)
    expect(api.ask).not.toHaveBeenCalled()
  })

  it('that is an entry beside words calling for the kind line shows the line with its draft (D156)', async () => {
    const line = 'Maaf kamu sedang mengalami ini.\n1. Hubungi 119.'
    vi.mocked(api.postJson).mockResolvedValue({ ...DRAFT, kind_line: line })
    const chat = useChat(() => null)
    await chat.send('pengen mati aja, makan 20rb', [])
    expect(chat.turns.value[0]?.kindLine).toBe(line)
    expect(chat.turns.value[0]?.draft?.draft_id).toBe('d1')
    expect(api.ask).not.toHaveBeenCalled()
  })

  it('that is an ordinary entry shows no kind line', async () => {
    vi.mocked(api.postJson).mockResolvedValue(DRAFT)
    const chat = useChat(() => null)
    await chat.send('nasi goreng 25rb', [])
    expect(chat.turns.value[0]?.kindLine).toBe('')
  })

  it('that is only an amount is asked its name, not asked as a question (D112)', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'needs_name', request_id: 'r1' })
    const chat = useChat(() => null)
    await chat.send('25rb', [])
    expect(chat.turns.value[0]?.note?.text).toContain('coffee 25rb')
    expect(api.ask).not.toHaveBeenCalled()
  })

  it('that is not an entry is asked, and the answer streams in', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
    vi.mocked(api.ask).mockResolvedValue(streamOf({ text: 'Rp57.000 ' }, { text: 'bulan ini.' }))
    const chat = useChat(() => 'b1')
    await chat.send('kopi bulan ini berapa?', [])
    expect(api.ask).toHaveBeenCalledWith('kopi bulan ini berapa?', 'b1')
    expect(chat.turns.value[0]?.answer).toBe('Rp57.000 bulan ini.')
  })

  it("the provider refused for credit is a refusal with its own words, not 'couldn't answer' (D115)", async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
    vi.mocked(api.ask).mockResolvedValue(streamOf({ type: 'error', request_id: 'r1', reason: 'provider_limit' }))
    const chat = useChat(() => 'b1')
    await chat.send('kopi bulan ini berapa?', [])
    expect(chat.turns.value[0]?.refusal).toBe('provider_limit')
    expect(chat.turns.value[0]?.problem).toBeFalsy()
  })

  it('any other error is the usual problem', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
    vi.mocked(api.ask).mockResolvedValue(streamOf({ type: 'error', request_id: 'r1' }))
    const chat = useChat(() => 'b1')
    await chat.send('kopi bulan ini berapa?', [])
    expect(chat.turns.value[0]?.problem).toBeTruthy()
    expect(chat.turns.value[0]?.refusal).toBeFalsy()
  })

  it('with receipts but no entry asks for the entry instead of a question', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
    const chat = useChat(() => null)
    await chat.send('ini struknya', [new File(['x'], 'struk.jpg')])
    expect(api.ask).not.toHaveBeenCalled()
    expect(chat.turns.value[0]?.note?.text).toContain('Write the entry too')
  })

  it("attaches the message's receipts once its entry is saved", async () => {
    vi.mocked(api.postJson).mockResolvedValue(DRAFT)
    vi.mocked(api.postForm).mockResolvedValue({ status: 'attached' })
    const chat = useChat(() => null)
    await chat.send('belanja 87rb', [new File(['a'], 'a.jpg'), new File(['b'], 'b.pdf')])
    const turn = chat.turns.value[0]!
    const entry = { entry_id: 'e1', transaction_name: 'Nasi goreng', amount_minor: 25000, currency: 'IDR' }
    await chat.saved(turn, {
      ...entry,
      occurred_on: '2026-12-05',
      direction: 'spending',
      category: null,
      status: 'saved',
    })
    expect(api.postForm).toHaveBeenCalledTimes(2)
    expect(turn.savedName).toBe('Nasi goreng')
  })
})

describe('the Ask thread kept by Yosan', () => {
  it('loads the thread, Telegram messages included', async () => {
    const fromTelegram = kept({ kind: 'entry', channel: 'telegram', text: 'bakso 20rb', outcome: 'saved' })
    vi.mocked(api.getJson).mockResolvedValue(
      threadOf({ ...fromTelegram, reply: { ...DRAFT, transaction_name: 'bakso' } }),
    )
    const chat = useChat(() => 'b1')
    await chat.load()
    expect(api.getJson).toHaveBeenCalledWith('/api/chat', { business_id: 'b1', after: null })
    expect(chat.turns.value.map((turn) => [turn.channel, turn.text, turn.savedName])).toEqual([
      ['telegram', 'bakso 20rb', 'bakso'],
    ])
  })

  it('a message sent here is not shown twice once Yosan has kept it', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ ...DRAFT, request_id: 'r1' })
    vi.mocked(api.getJson).mockResolvedValue(threadOf(kept({ kind: 'entry', request_id: 'r1', draft_id: 'd1' })))
    const chat = useChat(() => null)
    await chat.send('nasi goreng 25rb', [])
    expect(chat.turns.value.map((turn) => turn.messageId)).toEqual(['m1'])
  })

  it('an answered question is not shown twice once Yosan has kept it', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
    vi.mocked(api.ask).mockResolvedValue(streamOf({ text: 'Rp57.000' }, { type: 'done', request_id: 'r2' }))
    vi.mocked(api.getJson).mockResolvedValue(threadOf(kept({ request_id: 'r2', text: 'kopi?', answer: 'Rp57.000' })))
    const chat = useChat(() => null)
    await chat.send('kopi?', [])
    expect(chat.turns.value.map((turn) => turn.messageId)).toEqual(['m1'])
  })

  it('a just-answered question keeps how many entries its totals cover', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
    vi.mocked(api.ask).mockResolvedValue(
      streamOf({ text: 'Rp248.000' }, { type: 'done', request_id: 'r3', entry_count: 8 }),
    )
    vi.mocked(api.getJson).mockResolvedValue(threadOf())
    const chat = useChat(() => null)
    await chat.send('kopi bulan ini?', [])
    expect(chat.turns.value.at(-1)?.entryCount).toBe(8)
  })

  it('picks up only what came after the newest exchange it has seen', async () => {
    vi.mocked(api.getJson).mockResolvedValueOnce(threadOf(kept({ text: 'a', answer: 'b' })))
    const chat = useChat(() => null)
    await chat.load()
    vi.mocked(api.getJson).mockResolvedValueOnce(threadOf(kept({ message_id: 'm2', text: 'c', channel: 'telegram' })))
    await chat.catchUp()
    expect(api.getJson).toHaveBeenLastCalledWith('/api/chat', { business_id: null, after: 'm1' })
    expect(chat.turns.value.map((turn) => turn.text)).toEqual(['a', 'c'])
  })

  it('does not poll while the thread is still loading, so no message shows twice', async () => {
    vi.mocked(api.getJson).mockReturnValue(new Promise(() => undefined)) // the thread never arrives
    const chat = useChat(() => null)
    void chat.load()
    await chat.catchUp()
    expect(api.getJson).toHaveBeenCalledTimes(1)
  })

  it('a new topic is a marker in the thread', async () => {
    vi.mocked(api.getJson).mockResolvedValue(threadOf(kept({ message_id: 't1', kind: 'topic' })))
    const chat = useChat(() => null)
    await chat.startTopic()
    expect(api.postJson).toHaveBeenCalledWith('/api/chat/topics', { business_id: null })
    expect(chat.turns.value[0]?.kind).toBe('topic')
  })

  it('a turned-down draft says so instead of offering its buttons again', () => {
    const turn = turnFromMessage(1, kept({ kind: 'entry', outcome: 'discarded', reply: DRAFT }))
    expect([turn.draft, turn.isDiscarded]).toEqual([null, true])
  })

  it('a kept bare amount shows its name question again after a reload', () => {
    const waiting = kept({ kind: 'entry', channel: 'telegram', text: '25rb', reply: { status: 'needs_name' } })
    const turn = turnFromMessage(1, waiting)
    expect(turn.note).toEqual({ kind: 'question', text: expect.stringContaining('25rb for what?') })
  })

  it('a kept batal shows that the amount was not noted after a reload', () => {
    const turn = turnFromMessage(1, kept({ kind: 'entry', text: 'batal', reply: { status: 'name_cancelled' } }))
    expect(turn.note).toEqual({ kind: 'info', text: "Okay, I won't note that amount." })
  })

  it('a message refused for a card number says it was not kept, with the lock note', () => {
    const refused = kept({ kind: 'entry', request_id: 'r1', reply: { status: 'sensitive_number' } })
    const turn = turnFromMessage(1, refused)
    expect(turn.text).toBe(i18n.global.t('ask.numberNotKept'))
    expect(turn.note).toEqual({ kind: 'lock', text: i18n.global.t('add.sensitive') })
  })
})

describe('Riwayat', () => {
  it('groups messages by day, newest day first, without topic markers', () => {
    const turns = [
      turnFromMessage(1, kept({ text: 'old', created_at: '2026-12-05T03:00:00' })),
      turnFromMessage(2, kept({ kind: 'topic', created_at: '2026-12-06T03:00:00' })),
      turnFromMessage(3, kept({ text: 'new', created_at: '2026-12-06T04:00:00' })),
    ]
    const days = historyByDay(turns).map((day) => [day.day, day.turns.map((turn) => turn.text)])
    expect(days).toEqual([
      ['2026-12-06', ['new']],
      ['2026-12-05', ['old']],
    ])
  })

  it('names today and yesterday', () => {
    const today = new Date(2026, 11, 6, 12)
    expect([dayLabel('2026-12-06', today), dayLabel('2026-12-05', today)]).toEqual(['Today', 'Yesterday'])
  })
})

describe('a question Yosan could not answer', () => {
  it('asks it again on "Coba lagi", leaving one turn with the answer', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
    vi.mocked(api.ask).mockRejectedValueOnce(new Error('offline'))
    const chat = useChat(() => null)
    await chat.send('sisa uangku berapa?', [])
    expect(chat.turns.value[0]?.problem).not.toBe('')
    vi.mocked(api.ask).mockResolvedValue(streamOf({ text: 'Sisa Rp1.000.000' }))
    await chat.retry(chat.turns.value[0]!)
    expect(chat.turns.value).toHaveLength(1)
    expect(chat.turns.value[0]?.text).toBe('sisa uangku berapa?')
    expect(chat.turns.value[0]?.answer).toContain('Sisa Rp1.000.000')
  })
})
