// The admin's Pembayaran (D136): each request offers only the actions its state allows,
// Setujui checks "has the money arrived?" with who, how much, the months and the new last day,
// and warns when there is no proof; Tolak needs the reason the person reads; nothing is sent
// twice; a request that changed meanwhile says so and reloads; the account people see shows
// even with no request, and says so when the server has none.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { listedFor, mayOpen, MORE, PAGES, SIDEBAR, type Viewer } from '@/lib/pages'
import { actionsFor, type PaymentItem, type PaymentList } from '@/lib/payments'
import PaymentsPage from '@/pages/PaymentsPage.vue'
import { FAKE_PAY_TO, requestIn } from './planFixtures'

const CONFLICT = 409

function itemWith(request: PaymentItem['request'], changes: Partial<PaymentItem> = {}): PaymentItem {
  return {
    request,
    tag: 'Y-7Q2',
    display_name: 'Contoh Orang',
    username: 'contoh',
    channel: 'telegram',
    plan_now: 'gratis',
    proofs: [{ proof_id: 'proof-1', media_type: 'image/webp' }],
    ends_on_if_approved: null,
    ...changes,
  }
}

function listOf(items: PaymentItem[], changes: Partial<PaymentList> = {}): PaymentList {
  return { items, next: null, pay_to: FAKE_PAY_TO, ...changes }
}

async function pageWith(...lists: PaymentList[]) {
  const read = vi.spyOn(api, 'getJson')
  for (const list of lists) read.mockResolvedValueOnce(structuredClone(list))
  read.mockResolvedValue(structuredClone(lists.at(-1)))
  const page = mount(PaymentsPage, { global: { stubs: { teleport: true } } })
  await flushPromises()
  return { page, read }
}

afterEach(() => vi.restoreAllMocks())

describe('which actions a request offers', () => {
  it('offers Setujui and Tolak on a proof, Batalkan once approved, and Dikembalikan once', () => {
    expect(actionsFor(requestIn('waiting_payment'))).toEqual(['approve'])
    expect(actionsFor(requestIn('proof_sent'))).toEqual(['approve', 'reject', 'returned'])
    expect(actionsFor(requestIn('active'))).toEqual(['undo', 'returned'])
    expect(actionsFor(requestIn('undone', { returned_at: '2027-01-12T03:00:00Z' }))).toEqual([])
  })
})

describe('the Pembayaran menu item', () => {
  const ADMIN: Viewer = { isApproved: true, isAdmin: true }
  const PAYMENTS_PAGE = PAGES.find((page) => page.name === 'payments')

  it('is the admin’s alone, and there while plans are off', () => {
    const names = (viewer: Viewer, list: string[]) => listedFor(viewer, list).map((page) => page.name)
    expect(names(ADMIN, SIDEBAR)).toContain('payments')
    expect(names(ADMIN, MORE)).toContain('payments')
    expect(names({ ...ADMIN, isAdmin: false }, SIDEBAR)).not.toContain('payments')
    expect(PAYMENTS_PAGE && mayOpen(PAYMENTS_PAGE, { ...ADMIN, isAdmin: false })).toBe(false)
  })
})

describe('the Pembayaran page', () => {
  it('checks "has the money arrived?" with who, the amount, the months and the new last day', async () => {
    const waiting = itemWith(requestIn('proof_sent'), { ends_on_if_approved: '2027-04-12' })
    const { page } = await pageWith(listOf([waiting]))
    await page.get('[data-test=payment-approve]').trigger('click')
    expect(page.text()).toContain('Has the money arrived?')
    expect(page.get('[data-test=approve-who]').text()).toBe('Rp120.000 from Contoh Orang · @contoh · Y-7Q2, 3 months.')
    expect(page.get('[data-test=approve-ends]').text()).toBe('Their Pribadi runs until 12 Apr 2027 at the latest.')
    expect(page.text()).not.toContain('no transfer proof')
  })

  it('gives someone already on Pribadi their exact new last day, not the latest one', async () => {
    const renewing = itemWith(requestIn('proof_sent'), { plan_now: 'pribadi', ends_on_if_approved: '2027-05-09' })
    const { page } = await pageWith(listOf([renewing]))
    await page.get('[data-test=payment-approve]').trigger('click')
    expect(page.get('[data-test=approve-ends]').text()).toBe('Their Pribadi runs until 9 May 2027.')
  })

  it('names the plan as people read it, capital first', async () => {
    const { page } = await pageWith(listOf([itemWith(requestIn('proof_sent'))]))
    expect(page.text()).toContain('Plan now: Gratis')
    expect(page.text()).toContain('Pribadi · 3 months')
  })

  it('warns before Setujui when no proof was sent', async () => {
    const { page } = await pageWith(listOf([itemWith(requestIn('waiting_payment'), { proofs: [] })]))
    await page.get('[data-test=payment-approve]').trigger('click')
    expect(page.text()).toContain('There’s no transfer proof yet.')
  })

  it('sends Setujui once, then loads the list again', async () => {
    const approved = itemWith(requestIn('approved'))
    const { page, read } = await pageWith(listOf([itemWith(requestIn('proof_sent'))]), listOf([approved]))
    let finish: (value: unknown) => void = () => {}
    const decide = vi.spyOn(api, 'postJson').mockReturnValue(new Promise((done) => (finish = done)))
    await page.get('[data-test=payment-approve]').trigger('click')
    await page.get('[data-test=confirm]').trigger('click')
    expect(page.get('[data-test=payment-approve]').attributes('disabled')).toBeDefined()
    finish({ request: approved.request })
    await flushPromises()
    expect(decide).toHaveBeenCalledTimes(1)
    expect(decide).toHaveBeenCalledWith('/api/admin/payments/request-1/approve')
    expect(read).toHaveBeenCalledTimes(2)
    expect(page.text()).toContain('Approved.')
  })

  it('sends Tolak only with the reason the person reads', async () => {
    const { page } = await pageWith(listOf([itemWith(requestIn('proof_sent'))]))
    const decide = vi.spyOn(api, 'postJson').mockResolvedValue({ request: requestIn('rejected') })
    await page.get('[data-test=payment-reject]').trigger('click')
    expect(page.get('[data-test=confirm]').attributes('disabled')).toBeDefined()
    await page.get('[data-test=note]').setValue('  Jumlahnya kurang  ')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(decide).toHaveBeenCalledWith('/api/admin/payments/request-1/reject', { reason: 'Jumlahnya kurang' })
  })

  it('says a request changed meanwhile and loads the list again', async () => {
    const { page, read } = await pageWith(listOf([itemWith(requestIn('proof_sent'))]))
    vi.spyOn(api, 'postJson').mockRejectedValue(new api.ApiError(CONFLICT, 'wrong_state'))
    await page.get('[data-test=payment-approve]').trigger('click')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(page.text()).toContain('This request has changed')
    expect(read).toHaveBeenCalledTimes(2)
  })

  it('opens a photo in a new tab and offers a PDF as a download, with no opener', async () => {
    const proofs = [
      { proof_id: 'photo-1', media_type: 'image/webp' },
      { proof_id: 'pdf-1', media_type: 'application/pdf' },
    ]
    const { page } = await pageWith(listOf([itemWith(requestIn('proof_sent'), { proofs })]))
    const links = page.findAll('[data-test=payment-proof]')
    expect(links.map((link) => link.text())).toEqual(['Photo 1', 'PDF 2 (downloads)'])
    expect(links[1]?.attributes('href')).toBe('/api/admin/payments/request-1/proofs/pdf-1')
    expect(links[0]?.attributes('rel')).toBe('noopener noreferrer')
  })

  it('shows the account people see with no request, and says so when the server has none', async () => {
    const { page } = await pageWith(listOf([]))
    expect(page.get('[data-test=pay-number]').text()).toBe(FAKE_PAY_TO.number)
    expect(page.find('[data-test=pay-amount]').exists()).toBe(false)
    const empty = await pageWith(listOf([], { pay_to: null }))
    expect(empty.page.text()).toContain('nobody can pay')
  })

  it('adds older ones under the list with the last one shown', async () => {
    const first = itemWith(requestIn('active'))
    const older = itemWith(requestIn('undone', { request_id: 'request-0' }))
    const { page, read } = await pageWith(listOf([first], { next: 'request-1' }), listOf([older]))
    await page.get('[data-test=payments-more]').trigger('click')
    await flushPromises()
    expect(read).toHaveBeenLastCalledWith('/api/admin/payments', { view: 'waiting', q: '', before: 'request-1' })
    expect(page.findAll('[data-test=payment-who]')).toHaveLength(2)
  })
})
