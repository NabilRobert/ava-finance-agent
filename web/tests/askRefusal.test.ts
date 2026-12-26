// Ask's refusals in words (ChatTurn.vue): Yosan sends a reason code, the page says what it means.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ChatTurn from '@/components/ask/ChatTurn.vue'
import type { ChatTurn as ChatTurnData } from '@/lib/chat'
import { newTurn } from '@/lib/chatThread'

describe('a refused question', () => {
  it('is told in words, not as its code', () => {
    const turn: ChatTurnData = { ...newTurn(1, 'kopi bulan ini?', []), refusal: 'budget_exhausted' }
    const text = mount(ChatTurn, { props: { turn, businessId: null } }).text()
    expect(text).toContain('Ask again tomorrow')
    expect(text).not.toContain('budget_exhausted')
  })

  it("the provider's spend limit says Yosan is resting, never money (D115)", () => {
    const turn: ChatTurnData = { ...newTurn(1, 'kopi?', []), refusal: 'provider_limit' }
    const text = mount(ChatTurn, { props: { turn, businessId: null } }).text()
    expect(text).toContain('short break')
    expect(text).not.toContain('provider_limit')
  })

  it('shows its code when it has no words yet', () => {
    const turn: ChatTurnData = { ...newTurn(1, 'kopi?', []), refusal: 'something_new' }
    expect(mount(ChatTurn, { props: { turn, businessId: null } }).text()).toContain('something_new')
  })
})
