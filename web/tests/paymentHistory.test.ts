// Riwayat pembayaran on Paket (D135): each payment's badge, the fold that opens it like a
// receipt, its proofs (a photo, a PDF, removed after a year), older pages, a failed load that
// leaves the rest of the page alone, no section with no payments, and the plan card's paid
// days.
import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { OwnPayment, OwnPayments } from '@/lib/ownPayments'
import type { RequestState } from '@/lib/plan'
import { session } from '@/lib/session'
import { planToday, summaryWith, viewWith } from './planFixtures'
import { ME, pageWith } from './planPageMount'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ replace: vi.fn() }),
}))

const PAID = summaryWith(planToday('paid', '2027-04-30'))
const PHOTO = { proof_id: 'p-1', media_type: 'image/webp', sent_at: '2027-01-10T02:00:00Z' }
const PDF = { proof_id: 'p-2', media_type: 'application/pdf', sent_at: '2027-01-10T03:00:00Z' }

function paymentIn(state: RequestState, extra: Partial<OwnPayment> = {}): OwnPayment {
  return {
    request_id: `r-${state}`,
    plan: 'pribadi',
    months: 3,
    amount_minor: 120_000,
    currency: 'IDR',
    state,
    standing: null,
    created_at: '2027-01-09T05:00:00Z',
    proof_sent_at: null,
    decided_at: null,
    reject_reason: null,
    returned_at: null,
    first_day: null,
    last_day: null,
    code: null,
    proofs: [],
    proofs_removed: false,
    ...extra,
  }
}

const ACTIVE = paymentIn('active', {
  standing: 'active',
  proof_sent_at: '2027-01-10T02:00:00Z',
  decided_at: '2027-01-11T02:00:00Z',
  first_day: '2027-01-31',
  last_day: '2027-04-30',
  code: '12345',
  proofs: [PHOTO, PDF],
})
const listOf = (items: OwnPayment[], next: string | null = null): OwnPayments => ({ items, next })
const history = (payments: OwnPayments | Error) => pageWith(PAID, viewWith(null), payments)

beforeEach(() => {
  session.me = { ...ME }
})

afterEach(() => {
  vi.restoreAllMocks()
  session.me = null
})

describe('a payment’s badge', () => {
  it.each([
    ['active', { standing: 'active' }, 'Active'],
    ['active', { standing: 'upcoming', first_day: '2027-05-01' }, 'Starts 1 May 2027'],
    ['active', { standing: 'ended' }, 'Ended'],
    ['approved', { first_day: '2027-02-01' }, 'Starts 1 Feb 2027'],
    ['waiting_payment', {}, 'Waiting for the transfer'],
    ['proof_sent', {}, 'Being checked'],
    ['rejected', { reject_reason: 'Wrong amount' }, 'Rejected'],
    ['cancelled', {}, 'Cancelled'],
    ['undone', {}, 'Cancelled'],
    ['undone', { returned_at: '2027-01-12T02:00:00Z' }, 'Returned'],
  ] as const)('reads %s (%o) as %s', async (state, extra, badge) => {
    const page = await history(listOf([paymentIn(state, extra)]))
    expect(page.get('[data-test=own-payment-badge]').text()).toBe(badge)
  })
})

describe('Riwayat pembayaran', () => {
  it('shows each payment folded, with its day, length and amount', async () => {
    const page = await history(listOf([ACTIVE]))
    expect(page.get('[data-test=own-payment-toggle]').text()).toBe('9 Jan 2027 · 3 months · Rp120.000')
    expect(page.get('[data-test=own-payment-receipt]').attributes('style')).toContain('display: none')
  })

  it('opens into a receipt of what happened when', async () => {
    const page = await history(listOf([ACTIVE]))
    await page.get('[data-test=own-payment-toggle]').trigger('click')
    const receipt = page.get('[data-test=own-payment-receipt]')
    expect(receipt.attributes('style') ?? '').not.toContain('display: none')
    expect(receipt.get('[data-test=receipt-signedUp]').text()).toBe('9 Jan 2027')
    expect(receipt.get('[data-test=receipt-proofSent]').text()).toBe('10 Jan 2027')
    expect(receipt.text()).toContain('Approved')
    expect(receipt.get('[data-test=receipt-period]').text()).toBe('31 Jan 2027 – 30 Apr 2027')
    expect(receipt.get('[data-test=receipt-plan]').text()).toBe('Pribadi, 3 months')
    expect(receipt.get('[data-test=receipt-amount]').text()).toBe('Rp120.000')
    expect(receipt.get('[data-test=receipt-code]').text()).toBe('12345')
  })

  it('gives a rejected payment its reason and a returned one its day', async () => {
    const rejected = paymentIn('rejected', { reject_reason: 'Wrong amount', decided_at: '2027-01-11T02:00:00Z' })
    const returned = paymentIn('undone', { request_id: 'r-2', returned_at: '2027-01-12T02:00:00Z' })
    const page = await history(listOf([rejected, returned]))
    const [first, second] = page.findAll('[data-test=own-payment-receipt]')
    expect(first?.get('[data-test=receipt-reason]').text()).toBe('Wrong amount')
    expect(first?.text()).toContain('Rejected')
    expect(second?.get('[data-test=receipt-returned]').text()).toBe('12 Jan 2027')
  })

  it('opens a photo proof in a new tab and offers a PDF as a download, from their own route', async () => {
    const page = await history(listOf([ACTIVE]))
    const [photo, pdf] = page.findAll('[data-test=payment-proof]')
    expect(photo?.attributes('href')).toBe('/api/plan/payments/r-active/proofs/p-1')
    expect(photo?.attributes('target')).toBe('_blank')
    expect(photo?.text()).toBe('Photo 1')
    expect(pdf?.text()).toBe('PDF 2 (downloads)')
  })

  it('says when the proofs were removed after their year', async () => {
    const page = await history(listOf([paymentIn('active', { standing: 'ended', proofs_removed: true })]))
    expect(page.get('[data-test=proofs-none]').text()).toBe('The proofs were removed after a year.')
  })

  it('adds older payments under the list, asking after the last one shown', async () => {
    const page = await history(listOf([ACTIVE], 'r-active'))
    const older = vi.spyOn(api, 'getJson').mockResolvedValue(listOf([paymentIn('proof_sent', { request_id: 'r-0' })]))
    await page.get('[data-test=payment-history-more]').trigger('click')
    await flushPromises()
    expect(older).toHaveBeenCalledWith('/api/plan/payments', { before: 'r-active' })
    expect(page.findAll('[data-test=own-payment]')).toHaveLength(2)
    expect(page.find('[data-test=payment-history-more]').exists()).toBe(false)
  })

  it('isn’t shown with no payments', async () => {
    const page = await history(listOf([]))
    expect(page.find('[data-test=payment-history]').exists()).toBe(false)
    expect(page.find('[data-test=plan-standing]').exists()).toBe(true)
  })

  it('says a failed load failed, with a retry, and leaves the rest of the page', async () => {
    const page = await history(new Error('offline'))
    expect(page.get('[data-test=payment-history]').text()).toContain('couldn’t be loaded')
    expect(page.find('[data-test=plan-standing]').exists()).toBe(true)
    expect(page.find('[data-test=plan-offers]').exists()).toBe(true)
    vi.spyOn(api, 'getJson').mockResolvedValue(listOf([ACTIVE]))
    await page.get('[data-test=payment-history-retry]').trigger('click')
    await flushPromises()
    expect(page.findAll('[data-test=own-payment]')).toHaveLength(1)
  })
})

describe('the plan card of a paid plan', () => {
  it('says when its days began and end, and the length, amount and day it was paid', async () => {
    const page = await history(listOf([ACTIVE]))
    expect(page.get('[data-test=plan-paid]').text()).toBe(
      'Started 31 Jan 2027, runs until 30 Apr 2027.3 months for Rp120.000, paid 10 Jan 2027.',
    )
  })

  it('says nothing of a payment that hasn’t begun', async () => {
    const page = await history(listOf([paymentIn('proof_sent')]))
    expect(page.find('[data-test=plan-paid]').exists()).toBe(false)
  })
})
