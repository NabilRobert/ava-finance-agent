// An answer's sources line (AnswerSources.vue, bug 128): a total covers more entries than the
// answer cites, so the count is the total's, from Yosan, and the cited rows are its examples.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import AnswerSources from '@/components/ask/AnswerSources.vue'
import { turnFromMessage, type ChatMessage } from '@/lib/chatThread'
import type { Entry } from '@/lib/types'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

const KOPI: Entry = {
  entry_id: '6f5a573b-c859-4137-9c69-1ecd19b34b61',
  transaction_name: 'Kopi susu',
  amount_minor: 31_000,
  currency: 'IDR',
  occurred_on: '2026-12-08',
  direction: 'spending',
  category: 'Makan',
}

async function shown(count: number): Promise<string> {
  vi.mocked(api.getJson).mockResolvedValue({ entries: [KOPI], totals_minor_units: {}, is_truncated: false })
  const sources = mount(AnswerSources, { props: { ids: [KOPI.entry_id], count, businessId: null } })
  await flushPromises()
  return sources.text()
}

afterEach(() => vi.mocked(api.getJson).mockReset())

describe("an answer's sources", () => {
  it('count every entry its total covers, and show the cited ones as examples', async () => {
    const text = await shown(8)
    expect(text).toContain('Answered from 8 of your entries')
    expect(text).toContain('1 shown as an example')
    expect(text).toContain('Kopi susu')
  })

  it('count the cited entries when the answer searched none', async () => {
    const text = await shown(0)
    expect(text).toContain('Answered from 1 of your entries')
    expect(text).not.toContain('as an example')
  })

  it('keep their count when the thread is read again', () => {
    const message: ChatMessage = {
      message_id: 'm1',
      kind: 'question',
      channel: 'web',
      created_at: '2026-12-08T09:12:00+07:00',
      request_id: 'r1',
      draft_id: null,
      outcome: null,
      entry_id: null,
      receipts: [],
      text: 'kopi this month',
      answer: `**Rp248.000** [entry:${KOPI.entry_id}]`,
      entry_count: 8,
    }
    expect(turnFromMessage(1, message).entryCount).toBe(8)
  })
})
