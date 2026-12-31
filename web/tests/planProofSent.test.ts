// A proof of payment that was sent closes its question at once, before the page has read Ava
// again, so a second tap can't send it twice; a failed send keeps it (bug 299).
import { flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { session } from '@/lib/session'
import { UNPAID, requestIn, summaryWith, viewWith } from './planFixtures'
import { ME, NO_PAYMENTS, answering, pageWith } from './planPageMount'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ replace: vi.fn() }),
}))

const ENDED = summaryWith(UNPAID)
const WAITING = viewWith(requestIn('waiting_payment'))
const QUESTION = '[data-test=proof-check]'

beforeEach(() => {
  session.me = { ...ME }
  Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:bukti'), revokeObjectURL: vi.fn() })
})

afterEach(() => {
  vi.restoreAllMocks()
  session.me = null
})

async function pickAndSend(page: VueWrapper): Promise<void> {
  const input = page.get('[data-test=proof-pick] input')
  const file = new File(['proof'], 'bukti.jpg', { type: 'image/jpeg' })
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await page.get('[data-test=proof-send]').trigger('click')
  await flushPromises()
}

// Ava's next answers wait until the returned function is called, as on a slow connection.
function holdReads(): () => void {
  let letThrough = (): void => {}
  const isLetThrough = new Promise<void>((resolve) => (letThrough = resolve))
  const answer = vi.mocked(api.getJson).getMockImplementation()!
  vi.mocked(api.getJson).mockImplementation(async (path) => {
    await isLetThrough
    return answer(path)
  })
  return () => letThrough()
}

describe('a proof that was sent', () => {
  it('closes its question before the page has read again, and stays closed after', async () => {
    const page = await pageWith(ENDED, WAITING)
    vi.spyOn(api, 'postForm').mockResolvedValue(requestIn('proof_sent'))
    answering(ENDED, viewWith(requestIn('proof_sent')), NO_PAYMENTS)
    const letReadsThrough = holdReads()
    await pickAndSend(page)
    expect(page.find('[data-test=plan-step-waiting_payment]').exists()).toBe(true) // not read yet
    expect(page.find(QUESTION).exists()).toBe(false)
    letReadsThrough()
    await flushPromises()
    expect(page.find('[data-test=plan-step-proof_sent]').exists()).toBe(true)
    expect(page.find(QUESTION).exists()).toBe(false)
  })

  it('keeps its question after a failed send, and closes it once Send again works', async () => {
    const page = await pageWith(ENDED, WAITING)
    const upload = vi.spyOn(api, 'postForm').mockRejectedValueOnce(new TypeError('Failed to fetch'))
    await pickAndSend(page)
    expect(page.find(QUESTION).exists()).toBe(true)
    upload.mockResolvedValueOnce(requestIn('proof_sent'))
    await page.get('[data-test=proof-retry]').trigger('click')
    await flushPromises()
    expect(page.find(QUESTION).exists()).toBe(false)
  })
})
