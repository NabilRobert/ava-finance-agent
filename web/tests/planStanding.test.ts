// Paket without a Gratis plan (D160): the card says until when the free month or a plan runs,
// what not paying leads to and on which days, that a waiting proof stops both, and that a test
// user pays nothing. Someone frozen for not paying can still sign up, pay and take their data.
// Someone whose only chat is WhatsApp gets "sudah bayar" to send once a proof is in.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { session } from '@/lib/session'
import type { PlanToday } from '@/lib/plan'
import {
  TEST_USER,
  UNPAID,
  UNPAID_BUT_CHECKED,
  paidAhead,
  planToday,
  requestIn,
  summaryWith,
  viewWith,
} from './planFixtures'
import { ME, mountOptions, pageWith } from './planPageMount'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ replace: vi.fn() }),
}))

const PROOF_SENT = viewWith(requestIn('proof_sent'))

beforeEach(() => {
  session.me = { ...ME }
})

afterEach(() => {
  mountOptions.isWhatsAppConnected = true
  vi.restoreAllMocks()
  session.me = null
})

const paketOf = (today: PlanToday) => pageWith(summaryWith(today), viewWith(null))

describe('what not paying leads to', () => {
  it.each([
    ['free_month', '2027-02-03', '7 Feb 2027', '9 Mar 2027'],
    ['paid', '2027-01-12', '16 Jan 2027', '15 Feb 2027'], // ending soon
    ['grace', '2027-01-08', '12 Jan 2027', '11 Feb 2027'],
  ] as const)('names the freeze and the deletion while an end is near (%s)', async (reason, end, frozen, deleted) => {
    const said = (await paketOf(planToday(reason, end))).get('[data-test=plan-if-unpaid]').text()
    expect(said).toContain(`frozen from ${frozen}`)
    expect(said).toContain(`deleted on ${deleted}`)
  })

  it('says nothing of it beside months that are paid', async () => {
    const page = await paketOf(planToday('paid', '2027-06-30'))
    expect(page.get('[data-test=plan-note]').text()).toBe('Active until 30 Jun 2027.')
    expect(page.find('[data-test=plan-if-unpaid]').exists()).toBe(false)
  })

  it('calls paid days that follow the free month an active plan, with no word of a freeze', async () => {
    const page = await paketOf(paidAhead())
    expect(page.get('[data-test=plan-chip]').text()).toBe('Pribadi')
    expect(page.get('[data-test=plan-note]').text()).toBe('Active until 3 Mar 2027.')
    expect(page.find('[data-test=plan-if-unpaid]').exists()).toBe(false)
    expect(page.text()).not.toContain('free month')
  })

  it('names the last extra day, the day before the freeze', async () => {
    const page = await paketOf(planToday('grace', '2027-01-08'))
    expect(page.get('[data-test=plan-note]').text()).toContain('on the extra days, until 11 Jan 2027')
  })

  it('never says a proof is checked about a payment already approved (bug 276)', async () => {
    const page = await paketOf({ ...planToday('free_month', '2027-01-08'), payment_waiting: 'start' })
    expect(page.find('[data-test=plan-proof-waiting]').exists()).toBe(false)
  })

  it('says an opened account is approved and open, not that its proof is checked (bug 287)', async () => {
    const page = await paketOf({ ...UNPAID, payment_waiting: 'start' })
    expect(page.get('[data-test=plan-chip]').text()).toBe('Approved')
    expect(page.get('[data-test=plan-note]').text()).toBe('Your payment is approved, and your account is open.')
    expect(page.find('[data-test=plan-if-unpaid]').exists()).toBe(false)
    expect(page.find('[data-test=plan-still-works]').exists()).toBe(false)
  })

  it.each([
    ['on the extra days', { ...planToday('grace', '2026-12-31'), payment_waiting: 'check' as const }],
    ['past them', UNPAID_BUT_CHECKED],
  ])('says a waiting proof stops both, in place of the warning (%s)', async (_when, waiting) => {
    const page = await pageWith(summaryWith(waiting), PROOF_SENT)
    expect(page.get('[data-test=plan-proof-waiting]').text()).toContain('won’t be frozen or deleted')
    expect(page.find('[data-test=plan-if-unpaid]').exists()).toBe(false)
    expect(page.get('[data-test=plan-note]').text()).toBe('Your time ended 31 Dec 2026.')
    expect(page.get('[data-test=plan-chip]').text()).toBe('Proof being checked')
    expect(page.find('[data-test=plan-still-works]').exists()).toBe(false)
  })
})

describe('frozen for not paying', () => {
  it('says since when, when it is deleted, and what still works', async () => {
    const page = await paketOf(UNPAID)
    expect(page.get('[data-test=plan-note]').text()).toContain('frozen since 4 Jan 2027')
    expect(page.get('[data-test=plan-note]').text()).toContain('deleted on 3 Feb 2027')
    expect(page.get('[data-test=plan-still-works]').text()).toContain('read, correct, download and delete')
  })

  it('leaves both ways on: signing up, and taking the data', async () => {
    const page = await paketOf(UNPAID)
    expect(page.find('[data-test=plan-sign-up]').exists()).toBe(true)
    expect(page.get('[data-test=download-data]').attributes('href')).toBe('/api/export')
  })
})

describe('a test user', () => {
  it('has nothing to pay: no price, no sign-up, no refund note', async () => {
    const page = await paketOf(TEST_USER)
    expect(page.get('[data-test=plan-note]').text()).toContain('nothing to pay')
    expect(page.find('[data-test=plan-offers]').exists()).toBe(false)
    expect(page.find('[data-test=plan-sign-up]').exists()).toBe(false)
    expect(page.text()).not.toContain('Rp')
  })

  it('still sees a request they opened', async () => {
    const page = await pageWith(summaryWith(TEST_USER), PROOF_SENT)
    expect(page.text()).toContain('within 1-2 working days')
  })
})

describe('news of a payment on WhatsApp, where Yosan can’t write first', () => {
  const ASK = '[data-test=plan-ask-whatsapp]'

  it('gives someone with no other chat the words to send, typed in', async () => {
    session.me = { ...ME, has_only_whatsapp: true }
    const page = await pageWith(summaryWith(UNPAID), PROOF_SENT)
    expect(page.get(ASK).text()).toContain('Send “sudah bayar” to Yosan')
    expect(page.get(`${ASK} [data-test=whatsapp-link]`).attributes('href')).toBe(
      'https://wa.me/620000000000?text=sudah%20bayar',
    )
  })

  it('says nothing of it to someone with Telegram, or before a proof is sent', async () => {
    const withTelegram = await pageWith(summaryWith(UNPAID), PROOF_SENT)
    expect(withTelegram.find(ASK).exists()).toBe(false)
    session.me = { ...ME, has_only_whatsapp: true }
    const beforeProof = await pageWith(summaryWith(UNPAID), viewWith(requestIn('waiting_payment')))
    expect(beforeProof.find(ASK).exists()).toBe(false)
  })
})
