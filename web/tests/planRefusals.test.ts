// The plans' refusals in words (D129): what ran out, the day it comes back, and that the
// entries still save. Never a word about paying.
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import ChatTurn from '@/components/ask/ChatTurn.vue'
import { ApiError } from '@/lib/api'
import { useChat, type ChatTurn as ChatTurnData } from '@/lib/chat'
import { newTurn } from '@/lib/chatThread'
import { fullDate } from '@/lib/dates'
import { receiptFailureMessage } from '@/lib/failure'
import * as receipts from '@/lib/receipts'
import type { SavedEntry } from '@/lib/types'

vi.mock('@/lib/receipts', async (original) => ({
  ...(await original<typeof import('@/lib/receipts')>()),
  attachReceipts: vi.fn(),
}))

const ENTRY = { entry_id: 'e1', transaction_name: 'Indomaret' } as unknown as SavedEntry
const MONTH_USED = new ApiError(429, 'receipt_limit', { reason: 'receipt_limit', back_on: '2027-04-01' })

describe('one day in full', () => {
  it('is written as each language writes a date', () => {
    expect(fullDate('en', '2027-04-01')).toBe('1 April 2027')
    expect(fullDate('id', '2027-04-01')).toBe('1 April 2027')
    expect(fullDate('ja', '2027-04-01')).toBe('2027年4月1日')
  })
})

describe("a question past the plan's limit", () => {
  it('says the day the questions come back, and that entries still save', () => {
    const turn: ChatTurnData = {
      ...newTurn(1, 'kenapa boros?', []),
      refusal: 'question_limit',
      backOn: '2027-03-11',
    }
    const text = mount(ChatTurn, { props: { turn, businessId: null } }).text()
    expect(text).toContain('back on 11 March 2027')
    expect(text).toContain('entries still save')
    expect(text).not.toMatch(/pay|price|Rp/i)
  })

  it('points to the Plan page (D147)', () => {
    const turn: ChatTurnData = { ...newTurn(1, 'kenapa boros?', []), refusal: 'question_limit', backOn: '2027-03-11' }
    expect(mount(ChatTurn, { props: { turn, businessId: null } }).text()).toContain('on the Plan page')
  })
})

describe("a receipt past the month's photos", () => {
  it('says the photos are used up and when they are back', () => {
    const said = receiptFailureMessage(MONTH_USED)
    expect(said).toContain('used up')
    expect(said).toContain('1 April 2027')
  })

  it('after saving from Ask, says the entry is saved', async () => {
    vi.mocked(receipts.attachReceipts).mockRejectedValue(MONTH_USED)
    const turn = reactive(newTurn(1, 'struk 85rb', [new File(['x'], 'r.jpg')], 'entry'))
    await useChat(() => null).saved(turn, ENTRY)
    expect(turn.problem).toContain('1 April 2027')
  })

  it('without a day to say, is told as before', () => {
    expect(receiptFailureMessage(new ApiError(429, 'receipt_limit'))).not.toContain('{day}')
  })
})

describe("a refusal for today's budget, which may be Gratis's half (D130)", () => {
  it('never says the person used up their own questions', async () => {
    const said = await Promise.all(
      (['en', 'id', 'ja'] as const).map(
        async (lang) => (await import(`@/i18n/${lang}/pages.ts`)).default.ask.refusals.daily_limit as string,
      ),
    )
    expect(said.every((words) => words.length > 0)).toBe(true)
    expect(said.join('\n')).not.toMatch(/your questions|pertanyaanmu|質問の上限/)
  })
})
