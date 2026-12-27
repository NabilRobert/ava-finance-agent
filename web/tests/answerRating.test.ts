// 👍 and 👎 under Yosan's answers on the web (A7): the buttons, the thumb kept by the page
// and taken back when Yosan didn't keep it, and the thumb read back from the thread. An answer
// Yosan no longer has for them says so, not "try again" (bug 150).
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { useChat } from '@/lib/chat'
import { type ChatMessage, turnFromMessage } from '@/lib/chatThread'
import ChatTurn from '@/components/ask/ChatTurn.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

function answered(fields: Partial<ChatMessage> = {}): ChatMessage {
  return {
    message_id: 'm1',
    kind: 'question',
    channel: 'web',
    created_at: '2026-12-09T02:12:00Z',
    request_id: 'r1',
    draft_id: null,
    outcome: null,
    entry_id: null,
    receipts: [],
    text: 'berapa kopi?',
    answer: 'Rp35.000.',
    ...fields,
  }
}

beforeEach(() => vi.clearAllMocks())

describe('the thumbs under an answer', () => {
  it('shows them under a finished answer and says which was picked', async () => {
    const view = mount(ChatTurn, { props: { turn: turnFromMessage(1, answered()), businessId: null } })
    await view.get('[data-test=rate-down]').trigger('click')
    expect(view.emitted('rate')).toEqual([['down']])
  })

  it('reads the thumb kept in the thread back as pressed', () => {
    const turn = turnFromMessage(1, answered({ rating: 'up' }))
    const view = mount(ChatTurn, { props: { turn, businessId: null } })
    expect(view.get('[data-test=rate-up]').attributes('aria-pressed')).toBe('true')
  })

  it('leaves them off an answer Yosan never finished', () => {
    const turn = { ...turnFromMessage(1, answered()), isDone: false }
    const view = mount(ChatTurn, { props: { turn, businessId: null } })
    expect(view.find('[data-test=answer-rating]').exists()).toBe(false)
  })
})

describe('keeping a thumb', () => {
  it('sends it for the answer in the scope it was asked', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'rated', rating: 'up' })
    const chat = useChat(() => 'b1')
    const turn = turnFromMessage(1, answered())
    await chat.rate(turn, 'up')
    expect(api.postJson).toHaveBeenCalledWith('/api/questions/r1/feedback', { rating: 'up', business_id: 'b1' })
    expect(turn.rating).toBe('up')
  })

  it("takes it back, and says so, when Yosan didn't keep it", async () => {
    vi.mocked(api.postJson).mockRejectedValue(new Error('offline'))
    const chat = useChat(() => null)
    const turn = turnFromMessage(1, answered({ rating: 'up' }))
    await chat.rate(turn, 'down')
    expect(turn.rating).toBe('up')
    expect(turn.ratingProblem).toBe('unsaved')
  })

  it('says the answer can no longer be rated when Yosan has no such answer of theirs', async () => {
    vi.mocked(api.postJson).mockRejectedValue(new api.ApiError(404, 'not found'))
    const chat = useChat(() => null)
    const turn = turnFromMessage(1, answered())
    await chat.rate(turn, 'down')
    expect(turn.rating).toBeNull()
    expect(turn.ratingProblem).toBe('gone')
    const view = mount(ChatTurn, { props: { turn, businessId: null } })
    expect(view.get('[role=alert]').text()).toBe('This answer can’t be rated anymore.')
  })
})
