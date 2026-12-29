// The admin's Pembayaran (D136): each request offers only the actions its state allows,
// Setujui checks "has the money arrived?" with who, how much, the months and the new last day,
// and warns when there is no proof; Tolak needs the reason the person reads; nothing is sent
// twice; a request that changed meanwhile says so and reloads; the account people see shows
// even with no request, and says so when the server has none. Menunggu and Semua: Semua's
// filters, their Reset, an active request's standing, and only the latest answer shown.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { listedFor, mayOpen, MORE, PAGES, SIDEBAR, type Viewer } from '@/lib/pages'
import { actionsFor, type PaymentAction, type PaymentItem, type PaymentList, type Standing } from '@/lib/payments'
import type { RequestState } from '@/lib/plan'
import PaymentsPage from '@/pages/PaymentsPage.vue'
import { FAKE_PAY_TO, requestIn } from './planFixtures'

const CONFLICT = 409

function itemWith(request: PaymentItem['request'], changes: Partial<PaymentItem> = {}): PaymentItem {
  return {
    request,
    tag: 'Y-7Q2',
    display_name: 'Contoh Orang',
    yosan_username: null,
    telegram_username: 'contoh',
    contact_number: null,
    channel: 'telegram',
    plan_now: 'gratis',
    proofs: [{ proof_id: 'proof-1', media_type: 'image/webp' }],
    ends_on_if_approved: null,
    standing: null,
    ...changes,
  }
}

function listOf(items: PaymentItem[], changes: Partial<PaymentList> = {}): PaymentList {
  return { items, next: null, pay_to: FAKE_PAY_TO, ...changes }
}

async function pageWith(...lists: PaymentList[]) {
  // Each list read takes the next list, the last one again after; the page's other reads (the
  // income, the menu's count) answer by their path, so they take no list.
  const queued = [...lists]
  const read = vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
    if (path === '/api/admin/payments/income') return { months: [] }
    if (path === '/api/admin/payments/waiting-proofs') return { waiting: 0 }
    return structuredClone(queued.length > 1 ? queued.shift() : queued[0])
  })
  const page = mount(PaymentsPage, { global: { stubs: { teleport: true } } })
  await flushPromises()
  return { page, read }
}

afterEach(() => vi.restoreAllMocks())

// The list's reads alone: a decision also asks for the menu's count of waiting proofs.
const listReads = (read: { mock: { calls: unknown[][] } }): number =>
  read.mock.calls.filter((call) => call[0] === '/api/admin/payments').length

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
    expect(page.get('[data-test=confirm-who]').text()).toBe(
      'Rp120.000 from Telegram: Contoh Orang @contoh · #Y-7Q2, 3 months.',
    )
    expect(page.get('[data-test=approve-ends]').text()).toBe('Their Pribadi runs until 12 Apr 2027 at the latest.')
    expect(page.text()).not.toContain('no transfer proof')
  })

  it('gives someone already on Pribadi their exact new last day, not the latest one', async () => {
    const renewing = itemWith(requestIn('proof_sent'), { plan_now: 'pribadi', ends_on_if_approved: '2027-05-09' })
    const { page } = await pageWith(listOf([renewing]))
    await page.get('[data-test=payment-approve]').trigger('click')
    expect(page.get('[data-test=approve-ends]').text()).toBe('Their Pribadi runs until 9 May 2027.')
  })

  it('reads a 12-month request as 1 year, on the card and in the check', async () => {
    const yearly = itemWith(requestIn('proof_sent', { months: 12, amount_minor: 480_000 }))
    const { page } = await pageWith(listOf([yearly]))
    expect(page.text()).toContain('Pribadi · 1 year')
    await page.get('[data-test=payment-approve]').trigger('click')
    expect(page.get('[data-test=confirm-who]').text()).toContain('Rp480.000')
    expect(page.get('[data-test=confirm-who]').text()).toContain(', 1 year.')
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
    expect(listReads(read)).toBe(2)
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

  it.each([
    ['approve', 'proof_sent'],
    ['reject', 'proof_sent'],
    ['undo', 'active'],
    ['returned', 'active'],
  ] satisfies [PaymentAction, RequestState][])(
    'asks before %s, naming the person, amount and length, and sends nothing before the yes',
    async (action, state) => {
      const { page } = await pageWith(listOf([itemWith(requestIn(state))]))
      const decide = vi.spyOn(api, 'postJson').mockResolvedValue({ request: requestIn(state) })
      await page.get(`[data-test=payment-${action}]`).trigger('click')
      expect(page.get('[data-test=confirm-who]').text()).toBe(
        'Rp120.000 from Telegram: Contoh Orang @contoh · #Y-7Q2, 3 months.',
      )
      await page.get('[data-test=confirm-box]').trigger('keydown', { key: 'Escape' })
      expect(page.find('[data-test=confirm-box]').exists()).toBe(false)
      expect(decide).not.toHaveBeenCalled()

      await page.get(`[data-test=payment-${action}]`).trigger('click')
      if (action === 'reject') await page.get('[data-test=note]').setValue('Jumlahnya kurang')
      await page.get('[data-test=confirm]').trigger('click')
      await flushPromises()
      expect(decide).toHaveBeenCalledTimes(1)
      expect(decide.mock.calls[0]?.[0]).toBe(`/api/admin/payments/request-1/${action}`)
    },
  )

  it.each([
    ['active', 'active', true],
    ['active', 'upcoming', true],
    ['approved', null, true],
    ['active', 'ended', false],
    ['undone', null, false],
    ['rejected', null, false],
  ] satisfies [RequestState, Standing | null, boolean][])(
    'Dikembalikan on a plan that is %s (%s) points to Batalkan: %s',
    async (state, standing, pointsToUndo) => {
      const { page } = await pageWith(listOf([itemWith(requestIn(state), { standing })]))
      await page.get('[data-test=payment-returned]').trigger('click')
      expect(page.get('[data-test=confirm-box]').text()).toContain('They will be told.')
      expect(page.find('[data-test=returned-keeps-plan]').exists()).toBe(pointsToUndo)
    },
  )

  it('says a request changed meanwhile and loads the list again', async () => {
    const { page, read } = await pageWith(listOf([itemWith(requestIn('proof_sent'))]))
    vi.spyOn(api, 'postJson').mockRejectedValue(new api.ApiError(CONFLICT, 'wrong_state'))
    await page.get('[data-test=payment-approve]').trigger('click')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(page.text()).toContain('This request has changed')
    expect(listReads(read)).toBe(2)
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

// Opens Semua (the second list).
async function showAll(page: VueWrapper) {
  await page.get('[role=radio]:nth-child(2)').trigger('click')
  await flushPromises()
}

// Picks a filter by its menu's name and the option's words.
async function pick(page: VueWrapper, menu: string, option: string) {
  await page.get(`button[aria-label="${menu}"]`).trigger('click')
  const choice = page.findAll('[role=option]').find((shown) => shown.text() === option)
  if (!choice) throw new Error(`The ${menu} menu has no "${option}".`)
  await choice.trigger('click')
  await flushPromises()
}

const FILTERS_OFF = { view: 'all', q: '', before: null }

describe('Menunggu, Semua and its filters', () => {
  it('offers only Menunggu and Semua, Menunggu first', async () => {
    const { page } = await pageWith(listOf([]))
    expect(page.findAll('[role=radio]').map((option) => option.text())).toEqual(['Waiting', 'All'])
    expect(page.get('[role=radio][aria-checked=true]').text()).toBe('Waiting')
  })

  it('hides the filters under Menunggu and keeps the search', async () => {
    const { page } = await pageWith(listOf([]))
    expect(page.find('[data-test=payment-filters]').exists()).toBe(false)
    expect(page.find('[data-test=search]').exists()).toBe(true)
    await showAll(page)
    expect(page.find('[data-test=payment-filters]').exists()).toBe(true)
  })

  it.each([
    ['Status', 'Not active', { status: 'inactive' }],
    ['When', 'Ends this month', { when: 'ends_month' }],
    ['Via', 'WhatsApp', { channel: 'whatsapp' }],
  ])('sends the %s filter by its param name, with the search', async (menu, option, param) => {
    const { page, read } = await pageWith(listOf([]))
    await showAll(page)
    await page.get('[data-test=search]').setValue('contoh')
    await page.get('[data-test=search]').trigger('keydown', { key: 'Enter' })
    await pick(page, menu, option)
    expect(read).toHaveBeenLastCalledWith('/api/admin/payments', { ...FILTERS_OFF, q: 'contoh', ...param })
  })

  it('shows Reset only once a filter is set, and Reset clears every filter', async () => {
    const { page, read } = await pageWith(listOf([itemWith(requestIn('active'))]))
    await showAll(page)
    expect(page.find('[data-test=payments-reset]').exists()).toBe(false)
    await pick(page, 'Status', 'Active')
    await pick(page, 'Via', 'Web')
    await page.get('[data-test=payments-reset]').trigger('click')
    await flushPromises()
    expect(read).toHaveBeenLastCalledWith('/api/admin/payments', FILTERS_OFF)
    expect(page.find('[data-test=payments-reset]').exists()).toBe(false)
  })

  it('says no request matches the filters, and offers Reset there too', async () => {
    const { page, read } = await pageWith(listOf([]))
    await showAll(page)
    await pick(page, 'When', 'Just started')
    expect(page.get('[data-test=empty-state]').text()).toContain('No request matches these filters.')
    await page.get('[data-test=payments-reset-empty]').trigger('click')
    await flushPromises()
    expect(read).toHaveBeenLastCalledWith('/api/admin/payments', FILTERS_OFF)
  })

  it('starts again from the newest when a filter changes', async () => {
    const { page, read } = await pageWith(listOf([itemWith(requestIn('active'))], { next: 'request-1' }))
    await showAll(page)
    await page.get('[data-test=payments-more]').trigger('click')
    await flushPromises()
    await pick(page, 'Status', 'Approved')
    expect(read).toHaveBeenLastCalledWith('/api/admin/payments', { ...FILTERS_OFF, status: 'approved' })
  })

  it('never lets an older answer replace a newer one', async () => {
    const { page, read } = await pageWith(listOf([]))
    const answers: ((list: PaymentList) => void)[] = []
    read.mockImplementation(() => new Promise((answer) => answers.push(answer as (list: PaymentList) => void)))
    await showAll(page)
    await pick(page, 'Status', 'Rejected')
    answers[1]?.(listOf([itemWith(requestIn('rejected'), { display_name: 'Yang Baru' })]))
    await flushPromises()
    answers[0]?.(listOf([itemWith(requestIn('active'), { display_name: 'Yang Lama' })]))
    await flushPromises()
    expect(page.get('[data-test=payment-who]').text()).toContain('Yang Baru')
  })
})

describe('an active request’s badge', () => {
  it.each([
    ['active', 'Active'],
    ['upcoming', 'Starts 12 Feb 2027'],
    ['ended', 'Ended'],
  ] as const)('says where its paid days stand: %s', async (standing, badge) => {
    const active = itemWith(requestIn('active', { first_day: '2027-02-12' }), { standing })
    const { page } = await pageWith(listOf([active]))
    expect(page.get('[data-test=payment-badge]').text()).toBe(badge)
  })
})
