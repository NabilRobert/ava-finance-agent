// Paket asks for a contact number only once someone presses Daftar (D153): the prices show
// first, the box takes Daftar's place with the length kept, saving goes on with that sign-up,
// and there is a way back without giving a number. Every number is made up.
import { flushPromises, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import { session } from '@/lib/session'
import { planToday, requestIn, summaryWith, viewWith } from './planFixtures'
import { ME, NO_PAYMENTS, answering, pageWith } from './planPageMount'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ replace: vi.fn() }),
}))

const TOO_MANY = 429
const CONFLICT = 409
const NUMBER = '+6281200000002'
const GRATIS = summaryWith(planToday('gratis', null))
const NO_NUMBER = viewWith(null, { contact_number: null, can_remove_number: false })
const BOX = '[data-test=contact-number-step]'

beforeEach(() => {
  session.me = { ...ME }
})

afterEach(() => {
  vi.restoreAllMocks()
  session.me = null
})

async function pressDaftar(page: VueWrapper, months: number): Promise<void> {
  await page.get(`[data-test=plan-length-${months}] input`).setValue(true)
  await page.get('[data-test=plan-sign-up]').trigger('submit')
}

async function saveNumber(page: VueWrapper): Promise<void> {
  await page.get(`${BOX} input`).setValue('0812-0000-0002')
  await page.get(`${BOX} form`).trigger('submit')
  await flushPromises()
}

describe('Daftar without a contact number', () => {
  it('shows the lengths and prices first, and no box', async () => {
    const page = await pageWith(GRATIS, NO_NUMBER)
    expect(page.findAll('[data-test=plan-lengths] label')).toHaveLength(4)
    expect(page.get('[data-test=plan-total]').text()).toBe('Rp40.000')
    expect(page.find('[data-test=contact-number-form]').exists()).toBe(false)
  })

  it('opens the box in place, naming the length and price that go on', async () => {
    const signUp = vi.spyOn(api, 'postJson')
    const page = await pageWith(GRATIS, NO_NUMBER)
    await pressDaftar(page, 3)
    expect(page.get(`[data-test=plan-compare] ${BOX}`).text()).toContain('Pribadi 3 months, Rp120.000')
    expect(page.get('[data-test=plan-sign-up]').attributes('style')).toContain('display: none')
    expect(signUp).not.toHaveBeenCalled()
  })

  it('goes on with that sign-up once the number is saved, with no second Daftar', async () => {
    vi.spyOn(api, 'putJson').mockResolvedValue({ number: NUMBER, problem: null })
    const signUp = vi.spyOn(api, 'postJson').mockResolvedValue(requestIn('waiting_payment'))
    const page = await pageWith(GRATIS, NO_NUMBER)
    await pressDaftar(page, 3)
    answering(GRATIS, viewWith(requestIn('waiting_payment')), NO_PAYMENTS)
    await saveNumber(page)
    expect(signUp).toHaveBeenCalledTimes(1)
    expect(signUp).toHaveBeenCalledWith('/api/plan/request', { plan: 'pribadi', months: 3 })
    expect(page.find('[data-test=pay-number]').exists()).toBe(true)
  })

  it('makes no request for a bad number, and the box stays', async () => {
    vi.spyOn(api, 'putJson').mockResolvedValue({ number: null, problem: 'too_short' })
    const signUp = vi.spyOn(api, 'postJson')
    const page = await pageWith(GRATIS, NO_NUMBER)
    await pressDaftar(page, 3)
    await saveNumber(page)
    expect(signUp).not.toHaveBeenCalled()
    expect(page.find(BOX).exists()).toBe(true)
  })

  it('leads back to the prices with the same length picked, and gives nothing', async () => {
    const save = vi.spyOn(api, 'putJson')
    const page = await pageWith(GRATIS, NO_NUMBER)
    await pressDaftar(page, 6)
    await page.get('[data-test=contact-number-keep]').trigger('click')
    expect(page.find(BOX).exists()).toBe(false)
    expect(page.get('[data-test=plan-sign-up]').attributes('style') ?? '').not.toContain('none')
    expect(page.get('[data-test=plan-total]').text()).toBe('Rp240.000')
    expect(save).not.toHaveBeenCalled()
  })

  it('says why when the sign-up fails after the number, and Daftar works without the box', async () => {
    vi.spyOn(api, 'putJson').mockResolvedValue({ number: NUMBER, problem: null })
    const signUp = vi.spyOn(api, 'postJson').mockRejectedValue(new ApiError(TOO_MANY, 'rate_limited'))
    const page = await pageWith(GRATIS, NO_NUMBER)
    await pressDaftar(page, 3)
    answering(GRATIS, viewWith(null, { contact_number: NUMBER }), NO_PAYMENTS)
    await saveNumber(page)
    expect(page.get('[data-test=plan-sign-up]').text()).toContain('tomorrow')
    await pressDaftar(page, 3)
    expect(page.find(BOX).exists()).toBe(false)
    expect(signUp).toHaveBeenCalledTimes(2)
  })
})

describe('the number and Ava', () => {
  it('opens the box at the next Daftar when Ava says the number is gone', async () => {
    vi.spyOn(api, 'postJson').mockRejectedValue(new ApiError(CONFLICT, 'needs_contact_number'))
    const page = await pageWith(GRATIS, viewWith(null))
    answering(GRATIS, NO_NUMBER, NO_PAYMENTS)
    await pressDaftar(page, 1)
    await flushPromises()
    expect(page.get('[data-test=plan-sign-up]').text()).toContain('Add your WhatsApp or phone number first')
    await pressDaftar(page, 1)
    expect(page.find(BOX).exists()).toBe(true)
  })

  it('asks a payer from before in one box at a time, with the prices in sight', async () => {
    const page = await pageWith(summaryWith(planToday('paid', '2027-02-03')), NO_NUMBER)
    expect(page.find('[data-test=contact-number]').exists()).toBe(true)
    expect(page.find('[data-test=plan-total]').exists()).toBe(true)
    await pressDaftar(page, 3)
    await page.get('[data-test=confirm]').trigger('click')
    expect(page.findAll('[data-test=contact-number-form]')).toHaveLength(1)
    expect(page.find(BOX).exists()).toBe(true)
  })
})
