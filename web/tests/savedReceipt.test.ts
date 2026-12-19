// A receipt refused after its entry was saved (bugs 56b, 57b): the day's quota and a full
// disk are told as what they are, on Ask (lib/chat.ts saved); other refusals blame the file.
import { describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { ApiError } from '@/lib/api'
import { useChat } from '@/lib/chat'
import { newTurn } from '@/lib/chatThread'
import * as receipts from '@/lib/receipts'
import type { SavedEntry } from '@/lib/types'

vi.mock('@/lib/receipts', async (original) => ({
  ...(await original<typeof import('@/lib/receipts')>()),
  attachReceipts: vi.fn(),
}))

const ENTRY = { entry_id: 'e1', transaction_name: 'Indomaret' } as unknown as SavedEntry

async function problemAfter(error: unknown): Promise<string> {
  vi.mocked(receipts.attachReceipts).mockRejectedValue(error)
  const turn = reactive(newTurn(1, 'struk 85rb', [new File(['x'], 'r.jpg')], 'entry'))
  await useChat(() => null).saved(turn, ENTRY)
  return turn.problem
}

describe('a receipt refused after saving from Ask', () => {
  it('says the day’s receipts are used up, not that the file is wrong', async () => {
    const problem = await problemAfter(new ApiError(429, 'rate_limited'))
    expect(problem).toContain('Add more tomorrow')
    expect(problem).not.toMatch(/too large or an unsupported type/)
  })

  it('says receipts can’t be kept right now when the disk is full', async () => {
    const problem = await problemAfter(new ApiError(503, 'overloaded'))
    expect(problem).toContain('can’t be kept right now')
  })

  it('still blames the file when the file is the problem', async () => {
    const problem = await problemAfter(new ApiError(415, 'unsupported_file_type'))
    expect(problem).toMatch(/too large or an unsupported type/)
  })
})
