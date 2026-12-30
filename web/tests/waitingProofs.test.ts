// The count beside Pembayaran in the menu (D141): the proofs that wait for Setujui or Tolak,
// shown in the sidebar and gone at 0, and asked again once the admin has decided one.
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { listedFor, SIDEBAR } from '@/lib/pages'
import { loadWaitingProofs, paymentsState, type PaymentItem } from '@/lib/payments'
import SideNav from '@/layout/SideNav.vue'
import PaymentsPage from '@/pages/PaymentsPage.vue'
import { FAKE_PAY_TO, requestIn } from './planFixtures'

const COUNT = '/api/admin/payments/waiting-proofs'
const WAITING: PaymentItem = {
  request: requestIn('proof_sent'),
  tag: 'Y-7Q2',
  display_name: 'Contoh Orang',
  yosan_username: null,
  telegram_username: 'contoh',
  contact_number: null,
  channel: 'telegram',
  plan_now: 'pribadi',
  proofs: [{ proof_id: 'proof-1', media_type: 'image/webp' }],
  ends_on_if_approved: '2027-04-12',
  standing: null,
}

function sideNavWith(waiting: number) {
  const pages = listedFor({ isApproved: true, isAdmin: true }, SIDEBAR)
  const props = { pages, showScope: false, badges: { payments: waiting } }
  return mount(SideNav, { props, global: { stubs: { RouterLink: RouterLinkStub } } })
}

afterEach(() => {
  vi.restoreAllMocks()
  paymentsState.waitingProofs = 0
})

describe('the count beside Pembayaran', () => {
  it('shows how many proofs wait, and nothing at 0', () => {
    expect(sideNavWith(3).get('[data-test=badge-payments]').text()).toBe('3')
    expect(sideNavWith(0).find('[data-test=badge-payments]').exists()).toBe(false)
  })

  it('reads the count from Ava through the web', async () => {
    const read = vi.spyOn(api, 'getJson').mockResolvedValue({ waiting: 2 })
    await loadWaitingProofs()
    expect(read).toHaveBeenCalledWith(COUNT)
    expect(paymentsState.waitingProofs).toBe(2)
  })

  it('is asked again after Setujui, so a decided proof leaves it', async () => {
    paymentsState.waitingProofs = 1
    const read = vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
      if (path === COUNT) return { waiting: 0 }
      if (path === '/api/admin/payments/income') return { months: [] }
      return { items: [structuredClone(WAITING)], next: null, pay_to: FAKE_PAY_TO }
    })
    vi.spyOn(api, 'postJson').mockResolvedValue({ request: requestIn('approved') })
    const page = mount(PaymentsPage, { global: { stubs: { teleport: true } } })
    await flushPromises()
    await page.get('[data-test=payment-approve]').trigger('click')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(read).toHaveBeenCalledWith(COUNT)
    expect(paymentsState.waitingProofs).toBe(0)
  })
})
