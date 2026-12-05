import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { useChat } from '@/lib/chat'
import type { AnswerEvent, Draft } from '@/lib/types'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  ask: vi.fn(),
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

beforeEach(() => vi.clearAllMocks())

describe('a message in Ask', () => {
  it('that reads as an entry becomes a draft and is not asked', async () => {
    vi.mocked(api.postJson).mockResolvedValue(DRAFT)
    const chat = useChat(() => null)
    await chat.send('nasi goreng 25rb', [])
    expect(chat.turns.value[0]?.draft).toEqual(DRAFT)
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
