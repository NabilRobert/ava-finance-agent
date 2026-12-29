// The kind line above an entry's draft in Ask (ChatTurn.vue, D156): the entry is still offered,
// and the line comes first.
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import ChatTurn from '@/components/ask/ChatTurn.vue'
import type { ChatTurn as ChatTurnData } from '@/lib/chat'
import { newTurn } from '@/lib/chatThread'

const LINE = 'Maaf, kamu sedang mengalami ini.\n1. Hubungi 119.'
const DRAFT = { status: 'draft' as const, draft_id: 'd1', transaction_name: 'Makan', amount_minor: 20000 }

describe('an entry with the kind line', () => {
  it('shows the line above its draft', async () => {
    const turn: ChatTurnData = {
      ...newTurn(1, 'pengen mati aja, makan 20rb', [], 'entry'),
      kindLine: LINE,
      draft: DRAFT,
    }
    const shown = mount(ChatTurn, { props: { turn, businessId: null } })
    // The answer's body loads on its own (defineAsyncComponent).
    await vi.waitFor(() => expect(shown.html()).toContain('Hubungi 119.'))
    const html = shown.html()
    const lineAt = html.indexOf('data-test="kind-line"')
    expect(lineAt).toBeGreaterThan(-1)
    expect(lineAt).toBeLessThan(html.indexOf('Makan'))
  })

  it('shows no line for an ordinary entry', () => {
    const turn: ChatTurnData = { ...newTurn(1, 'makan 20rb', [], 'entry'), draft: DRAFT }
    expect(mount(ChatTurn, { props: { turn, businessId: null } }).html()).not.toContain('kind-line')
  })
})
