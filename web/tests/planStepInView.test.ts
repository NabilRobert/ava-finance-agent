// Daftar sits far below the step it opens, so the page goes up to that step, read out from its
// heading (bug 300): with and without the contact number asked first.
import { flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import { session } from '@/lib/session'
import { UNPAID, requestIn, summaryWith, viewWith } from './planFixtures'
import { ME, NO_PAYMENTS, answering, pageWith } from './planPageMount'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ replace: vi.fn() }),
}))

const CONFLICT = 409
const TOO_MANY = 429
const ENDED = summaryWith(UNPAID)
const WAITING = viewWith(requestIn('waiting_payment'))
const scrolledTo = vi.fn()

beforeEach(() => {
  session.me = { ...ME }
  // jsdom has none, so the page's own call is what's counted.
  Element.prototype.scrollIntoView = function (this: Element) {
    scrolledTo(this.textContent)
  }
})

afterEach(() => {
  vi.restoreAllMocks()
  scrolledTo.mockReset()
  Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
  document.body.replaceChildren()
  session.me = null
})

describe('the step Daftar opens', () => {
  const PAY_HEADING = '[data-test=plan-step-waiting_payment] h2'

  async function opened(contactNumber: string | null): Promise<VueWrapper> {
    const page = await pageWith(ENDED, viewWith(null, { contact_number: contactNumber }))
    document.body.append(page.element) // focus works only in the document
    return page
  }

  function expectLedTo(page: VueWrapper): void {
    const heading = page.get(PAY_HEADING)
    expect(document.activeElement).toBe(heading.element)
    expect(scrolledTo).toHaveBeenLastCalledWith(heading.text())
  }

  it('is brought into view with its heading in focus', async () => {
    const page = await opened('+6281200000002')
    vi.spyOn(api, 'postJson').mockResolvedValue(requestIn('waiting_payment'))
    answering(ENDED, WAITING, NO_PAYMENTS)
    await page.get('[data-test=plan-sign-up]').trigger('submit')
    await flushPromises()
    expectLedTo(page)
  })

  it('is brought into view after the contact number was asked first', async () => {
    const page = await opened(null)
    vi.spyOn(api, 'putJson').mockResolvedValue({ number: '+6281200000002', problem: null })
    vi.spyOn(api, 'postJson').mockResolvedValue(requestIn('waiting_payment'))
    await page.get('[data-test=plan-sign-up]').trigger('submit')
    answering(ENDED, WAITING, NO_PAYMENTS)
    await page.get('[data-test=contact-number-step] input').setValue('0812-0000-0002')
    await page.get('[data-test=contact-number-step] form').trigger('submit')
    await flushPromises()
    expectLedTo(page)
  })

  it('is brought into view when the request was already open, in another tab say', async () => {
    const page = await opened('+6281200000002')
    vi.spyOn(api, 'postJson').mockRejectedValue(new ApiError(CONFLICT, 'already_open'))
    answering(ENDED, WAITING, NO_PAYMENTS)
    await page.get('[data-test=plan-sign-up]').trigger('submit')
    await flushPromises()
    expectLedTo(page)
  })

  it('moves nobody away from Daftar when the sign-up failed there', async () => {
    const page = await opened('+6281200000002')
    vi.spyOn(api, 'postJson').mockRejectedValue(new ApiError(TOO_MANY, 'rate_limited'))
    await page.get('[data-test=plan-sign-up]').trigger('submit')
    await flushPromises()
    expect(page.get('[data-test=plan-sign-up]').text()).toContain('tomorrow')
    expect(scrolledTo).not.toHaveBeenCalled()
  })
})
