// Pemasukan on Pembayaran (D143): this month's sum and count, the earlier months under it, the
// CSV to download, what was sent back on its own line, a month with nothing as Rp0, a failed load that says so and leaves the
// list, and a new read after each decision.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { Income, MonthIncome } from '@/lib/income'
import type { PaymentItem } from '@/lib/payments'
import PaymentsPage from '@/pages/PaymentsPage.vue'
import { FAKE_PAY_TO, requestIn } from './planFixtures'

const INCOME = '/api/admin/payments/income'
const MONTH_PRICE = 40_000

function monthOf(firstDay: string, payments: number, amountMinor: number, returned = 0): MonthIncome {
  return {
    first_day: firstDay,
    currency: 'IDR',
    payments,
    amount_minor: amountMinor,
    returned_payments: returned,
    returned_minor: returned * MONTH_PRICE,
  }
}
const MARCH: Income = {
  months: [monthOf('2027-03-01', 2, 160_000), monthOf('2027-02-01', 1, 40_000, 1), monthOf('2026-12-01', 3, 360_000)],
}
const WAITING: PaymentItem = {
  request: requestIn('proof_sent'),
  tag: 'Y-7Q2',
  display_name: 'Contoh Orang',
  yosan_username: null,
  telegram_username: 'contoh',
  channel: 'telegram',
  plan_now: 'gratis',
  proofs: [{ proof_id: 'proof-1', media_type: 'image/webp' }],
  ends_on_if_approved: '2027-04-12',
  standing: null,
}

async function pageWith(income: Income | Error) {
  const read = vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
    if (path === INCOME) {
      if (income instanceof Error) throw income
      return structuredClone(income)
    }
    if (path === '/api/admin/payments/waiting-proofs') return { waiting: 0 }
    return { items: [structuredClone(WAITING)], next: null, pay_to: FAKE_PAY_TO }
  })
  const page = mount(PaymentsPage, { global: { stubs: { teleport: true } } })
  await flushPromises()
  return { page, read }
}

const incomeReads = (read: { mock: { calls: unknown[][] } }): number =>
  read.mock.calls.filter((call) => call[0] === INCOME).length

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2027-03-15T05:00:00Z'))
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('Pemasukan', () => {
  it('gives this month’s sum and count, then the earlier months, newest first', async () => {
    const { page } = await pageWith(MARCH)
    const thisMonth = page.get('[data-test=income-this-month]').text()
    expect(thisMonth).toContain('March 2027')
    expect(page.get('[data-test=income-this-month-amount]').text()).toBe('Rp160.000')
    expect(thisMonth).toContain('2 payments')
    const earlier = page.findAll('[data-test=income-month]').map((month) => month.text())
    expect(earlier[1]).toBe('December 2026 · 3 paymentsRp360.000')
  })

  it('gives what was sent back on its own line, under the month it was approved in', async () => {
    const { page } = await pageWith(MARCH)
    const [february, december] = page.findAll('[data-test=income-month]')
    expect(february?.get('[data-test=income-returned]').text()).toBe('Sent back Rp40.000 (1)')
    expect(february?.text()).toContain('1 paymentRp40.000')
    expect(december?.find('[data-test=income-returned]').exists()).toBe(false)
    expect(page.get('[data-test=income-this-month]').find('[data-test=income-returned]').exists()).toBe(false)
  })

  it('says Rp0 this month when nothing came in yet', async () => {
    const { page } = await pageWith({ months: MARCH.months.slice(1) })
    expect(page.get('[data-test=income-this-month-amount]').text()).toBe('Rp0')
    expect(page.get('[data-test=income-this-month]').text()).toContain('No payments')
    expect(page.findAll('[data-test=income-month]')).toHaveLength(2)
  })

  it('downloads the CSV from the admin’s own route', async () => {
    const { page } = await pageWith(MARCH)
    const download = page.get('[data-test=income-download]')
    expect(download.attributes('href')).toBe('/api/admin/payments/income.csv')
    expect(download.attributes('download')).toBeDefined()
  })

  it('says a failed load failed, with a retry, and leaves the list', async () => {
    const { page, read } = await pageWith(new Error('offline'))
    expect(page.get('[data-test=income]').text()).toContain('couldn’t be loaded')
    expect(page.find('[data-test=payment-approve]').exists()).toBe(true)
    await page.get('[data-test=income-retry]').trigger('click')
    expect(incomeReads(read)).toBe(2)
  })

  it('is read again after Setujui', async () => {
    const { page, read } = await pageWith(MARCH)
    vi.spyOn(api, 'postJson').mockResolvedValue({ request: requestIn('approved') })
    await page.get('[data-test=payment-approve]').trigger('click')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(incomeReads(read)).toBe(2)
  })
})
