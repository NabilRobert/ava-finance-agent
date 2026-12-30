// The Paket page in each state (D135): every one has a clear next step and a way on, the free
// month says until when and that paying adds after it, the bank sample shows only with an open
// unpaid request, a frozen person only looks, a failed upload keeps its file, and Ava's 404
// (plans off) sends the page home.
import { RouterLinkStub, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import type { PlanSummary } from '@/lib/plan'
import { planFailureMessage } from '@/lib/planPage'
import { session } from '@/lib/session'
import { FAKE_PAY_TO, UNPAID, paidAhead, planToday, requestIn, summaryWith, viewWith } from './planFixtures'
import { ME, NO_PAYMENTS, answering, mountOptions, pageWith } from './planPageMount'

const NOT_FOUND = 404
const routerReplace = vi.fn()
vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ replace: routerReplace }),
}))

const EXTRA_DAYS = summaryWith(planToday('grace', '2027-01-08'))

beforeEach(() => {
  session.me = { ...ME }
})

afterEach(() => {
  mountOptions.isWhatsAppConnected = true
  vi.restoreAllMocks()
  routerReplace.mockReset()
  session.me = null
})

describe('the Paket page', () => {
  it('says how soon an extra payment is sent back, and who gets the account number', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(null))
    expect(page.text()).toContain('sent within 7 working days')
    expect(page.text()).toContain('from you directly and not through Yosan')
  })

  it('says until when the free month runs and that paying now adds after it', async () => {
    const page = await pageWith(summaryWith(planToday('free_month', '2027-02-03')), viewWith(null))
    expect(page.get('[data-test=plan-note]').text()).toContain('runs until 3 Feb 2027')
    expect(page.get('[data-test=plan-note]').text()).toContain('never pay for the same day twice')
    expect(page.get('[data-test=plan-starts-after]').text()).toContain('after your free month ends')
  })

  it('signs up for the chosen months and then shows where to pay', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(null))
    const signUp = vi.spyOn(api, 'postJson').mockResolvedValue(requestIn('waiting_payment'))
    await page.get('[data-test=plan-length-3] input').setValue(true)
    answering(EXTRA_DAYS, viewWith(requestIn('waiting_payment')), NO_PAYMENTS)
    await page.get('[data-test=plan-sign-up]').trigger('submit')
    await flushPromises()
    expect(signUp).toHaveBeenCalledWith('/api/plan/request', { plan: 'pribadi', months: 3 })
    expect(page.get('[data-test=pay-number]').text()).toBe(FAKE_PAY_TO.number)
    expect(page.get('[data-test=pay-amount]').text()).toBe('Rp120.000')
  })

  it('asks for a username first, then signs up once it is saved', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(null, { has_username: false }))
    expect(page.find('[data-test=plan-sign-up]').exists()).toBe(false)
    const set = { outcome: 'set', username: 'citra2', problem: null, suggestion: null, next_change_on: null }
    vi.spyOn(api, 'postJson').mockResolvedValue(set)
    answering(EXTRA_DAYS, viewWith(null), NO_PAYMENTS)
    await page.get('[data-test=plan-username]').trigger('submit')
    await flushPromises()
    expect(page.find('[data-test=plan-step-needs_username]').exists()).toBe(false)
    expect(page.find('[data-test=plan-sign-up]').exists()).toBe(true)
  })

  it('offers 1 bulan, 3 bulan, 6 bulan and 1 tahun with Ava’s prices, 1 bulan first', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(null))
    const lengths = page.findAll('[data-test=plan-lengths] label').map((label) => label.text())
    expect(lengths).toEqual(['1 monthRp40.000', '3 monthsRp120.000', '6 monthsRp240.000', '1 yearRp480.000'])
    expect((page.get('[data-test=plan-length-1] input').element as HTMLInputElement).checked).toBe(true)
    expect(page.get('[data-test=plan-total]').text()).toBe('Rp40.000')
  })

  it('shows what Pribadi has with every limit, the daily cap included, and no other plan', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(null))
    expect(page.findAll('[data-test=plan-offers] article')).toHaveLength(1)
    expect(page.get('[data-test=offer-pribadi]').text()).toContain(
      '300 a month, at most 30 a day, then 3 a day until the 1st',
    )
    expect(page.text()).not.toContain('Usaha')
  })

  it("measures today's questions by what Ava leaves, so 3 a day after the 300 reads right", async () => {
    const afterTheMonth = {
      ...summaryWith(planToday('paid', '2027-03-03')),
      questions: { used: 300, left: 0, back_on: '2027-02-01' },
      questions_today: { used: 1, left: 2, back_on: '2027-01-11' },
    }
    const page = await pageWith(afterTheMonth, viewWith(null))
    expect(page.get('[data-test=usage-ai-today]').text()).toContain('1 of 3 · 2 left')
    expect(page.get('[data-test=usage-ai]').text()).toContain('300 of 300')
  })

  it('shows the reason with a rejected proof, and a way to send a new one', async () => {
    const rejected = requestIn('rejected', { reject_reason: 'Jumlahnya tidak cocok' })
    const page = await pageWith(EXTRA_DAYS, viewWith(rejected))
    expect(page.text()).toContain('The reason: Jumlahnya tidak cocok')
    expect(page.find('[data-test=proof-pick]').exists()).toBe(true)
  })

  it('says 1-2 working days once a proof is sent, and still lets them cancel', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(requestIn('proof_sent')))
    expect(page.text()).toContain('within 1-2 working days')
    expect(page.find('[data-test=plan-cancel]').exists()).toBe(true)
    expect(page.find('[data-test=pay-to]').exists()).toBe(false)
  })

  it('words the check time from Ava, in the pay steps and once a proof is sent', async () => {
    const slower = { ...EXTRA_DAYS, payment_check_working_days: { fewest: 3, most: 5 } }
    const waiting = await pageWith(slower, viewWith(requestIn('waiting_payment')))
    expect(waiting.text()).toContain('within 3-5 working days')
    const sent = await pageWith(slower, viewWith(requestIn('proof_sent')))
    expect(sent.text()).toContain('within 3-5 working days')
  })

  it('stops offering proofs once the try has all it can take', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(requestIn('proof_sent', { proofs_left: 0 })))
    expect(page.find('[data-test=proof-upload]').exists()).toBe(false)
  })
})

describe('the approved step', () => {
  const APPROVED = viewWith(requestIn('approved', { code: '12345', starts_by: '2027-01-13' }))

  it('copies the whole message, not only the digits', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText } })
    const page = await pageWith(EXTRA_DAYS, APPROVED)
    await page.get('[data-test=plan-code] [data-test=copy]').trigger('click')
    expect(writeText).toHaveBeenCalledWith('PAKET 12345')
  })

  it('offers Aktifkan first, then WhatsApp with the message typed in, and no Telegram', async () => {
    const page = await pageWith(EXTRA_DAYS, APPROVED)
    const code = page.get('[data-test=plan-code]').html()
    expect(code.indexOf('plan-activate')).toBeLessThan(code.indexOf('plan-code-whatsapp'))
    expect(page.get('[data-test=whatsapp-link]').attributes('href')).toBe(
      'https://wa.me/620000000000?text=PAKET%2012345',
    )
    expect(page.get('[data-test=plan-code]').text()).not.toContain('Telegram')
    expect(page.find('a[href^="https://t.me/"]').exists()).toBe(false)
  })

  it('offers only Aktifkan to someone whose WhatsApp is not connected', async () => {
    mountOptions.isWhatsAppConnected = false
    const page = await pageWith(EXTRA_DAYS, APPROVED)
    expect(page.find('[data-test=plan-activate]').exists()).toBe(true)
    expect(page.find('[data-test=plan-code-whatsapp]').exists()).toBe(false)
  })

  it('starts the plan with Aktifkan, and says it starts by itself otherwise', async () => {
    const page = await pageWith(EXTRA_DAYS, APPROVED)
    const activation = vi.spyOn(api, 'postJson').mockResolvedValue({ status: 'active', active_until: '2027-04-10' })
    expect(page.get('[data-test=plan-starts-by]').text()).toContain('starts by itself on 13 Jan 2027')
    await page.get('[data-test=plan-activate]').trigger('click')
    expect(activation).toHaveBeenCalledWith('/api/plan/request/activation', { code: null })
    expect(page.find('[data-test=plan-cancel]').exists()).toBe(false)
  })
})

describe('an approval for someone who already has Pribadi', () => {
  const RENEWED = viewWith(
    requestIn('approved', { code: '12345', starts_by: '2027-02-04', active_until: '2027-03-03' }),
  )

  it('says Pribadi carries on by itself to the new end, with no code needed', async () => {
    const page = await pageWith(summaryWith(planToday('paid', '2027-02-03')), RENEWED)
    expect(page.get('[data-test=plan-carries-on]').text()).toBe(
      'Your Pribadi carries on by itself until 3 Mar 2027. You don’t need to send the code to keep it.',
    )
    expect(page.find('[data-test=plan-starts-by]').exists()).toBe(false)
  })

  it.each(['grace', 'unpaid'] as const)(
    'says the same after the end (%s): nobody has to send the code',
    async (reason) => {
      const page = await pageWith(summaryWith(planToday(reason, '2027-01-08')), RENEWED)
      expect(page.find('[data-test=plan-carries-on]').exists()).toBe(true)
      expect(page.find('[data-test=plan-starts-by]').exists()).toBe(false)
    },
  )
})

describe('the daily limits', () => {
  const LIMITED = new ApiError(429, 'rate_limited', { status: 'refused', reason: 'rate_limited' })

  it('says too many proofs today, try again tomorrow', () => {
    expect(planFailureMessage(LIMITED, 'proof')).toBe(
      'You’ve sent too many proofs today, so this one wasn’t kept. Try again tomorrow.',
    )
  })

  it('says too many sign-ups today, try again tomorrow', () => {
    expect(planFailureMessage(LIMITED, 'sign-up')).toBe('You’ve signed up too many times today. Try again tomorrow.')
  })

  it('keeps "try again later" for anything else Ava limits', () => {
    expect(planFailureMessage(LIMITED, 'activate')).toBe('Too many tries. Try again later.')
  })
})

describe('the Paket page off its happy path', () => {
  it('keeps a proof whose upload failed, and sends it again with Send again', async () => {
    Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:bukti'), revokeObjectURL: vi.fn() })
    const page = await pageWith(EXTRA_DAYS, viewWith(requestIn('waiting_payment')))
    const upload = vi.spyOn(api, 'postForm').mockRejectedValueOnce(new TypeError('Failed to fetch'))
    const file = new File(['proof'], 'bukti.jpg', { type: 'image/jpeg' })
    const input = page.get('[data-test=proof-pick] input').element as HTMLInputElement
    Object.defineProperty(input, 'files', { value: [file] })
    await page.get('[data-test=proof-pick] input').trigger('change')
    expect(upload).not.toHaveBeenCalled() // the check asks first
    await page.get('[data-test=proof-send]').trigger('click')
    await flushPromises()
    upload.mockResolvedValueOnce(requestIn('proof_sent'))
    await page.get('[data-test=proof-retry]').trigger('click')
    await flushPromises()
    expect(upload).toHaveBeenCalledTimes(2)
    expect((upload.mock.calls[1]![1] as FormData).get('file')).toBe(file)
  })

  it('adds an email first, without leaving the page', async () => {
    session.me = { ...ME, email_signin: true, turnstile_site_key: '1x00000000000000000000AA' }
    const page = await pageWith(EXTRA_DAYS, viewWith(null, { has_email: false }))
    expect(page.find('[data-test=plan-add-email]').exists()).toBe(true)
    expect(page.find('[data-test=plan-sign-up]').exists()).toBe(false)
  })

  it('leads home when an email cannot be added yet', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(null, { has_email: false }))
    expect(page.text()).toContain('can’t be added on Yosan yet')
    expect(page.getComponent(RouterLinkStub).props('to')).toBe('/')
  })

  it('says paying is not available yet, with no sign-up and a way home', async () => {
    const page = await pageWith(EXTRA_DAYS, viewWith(null, { can_pay: false }))
    expect(page.text()).toContain('Paying isn’t available yet')
    expect(page.find('[data-test=plan-sign-up]').exists()).toBe(false)
    expect(page.getComponent(RouterLinkStub).props('to')).toBe('/')
  })

  it('lets a frozen person look and cancel, never sign up or send a proof', async () => {
    session.me = { ...ME, is_frozen: true }
    const page = await pageWith(EXTRA_DAYS, viewWith(requestIn('waiting_payment')))
    expect(page.text()).toContain('Your account is paused')
    expect(page.find('[data-test=proof-upload]').exists()).toBe(false)
    expect(page.find('[data-test=plan-sign-up]').exists()).toBe(false)
    expect(page.find('[data-test=plan-cancel]').exists()).toBe(true)
  })

  it('lets a frozen person change or remove the number they gave (D153)', async () => {
    session.me = { ...ME, is_frozen: true }
    const page = await pageWith(EXTRA_DAYS, viewWith(null))
    expect(page.find('[data-test=contact-number-remove]').exists()).toBe(true)
    await page.get('[data-test=contact-number-change]').trigger('click')
    expect(page.find('[data-test=contact-number-input]').exists()).toBe(true)
  })

  it('asks a frozen person without a number for none, even beside an open request', async () => {
    session.me = { ...ME, is_frozen: true }
    const without = { contact_number: null, can_remove_number: false }
    const page = await pageWith(EXTRA_DAYS, viewWith(requestIn('waiting_payment'), without))
    expect(page.find('[data-test=contact-number]').exists()).toBe(false)
    expect(page.find('[data-test=contact-number-input]').exists()).toBe(false)
  })

  it('goes home when Ava says plans are off', async () => {
    await pageWith(new api.ApiError(NOT_FOUND, 'Not Found'), viewWith(null))
    expect(routerReplace).toHaveBeenCalledWith('/')
  })

  it('offers to try again when the plan cannot be read', async () => {
    const page = await pageWith(new TypeError('Failed to fetch'), viewWith(null))
    expect(page.text()).toContain('Your plan couldn’t be loaded')
    expect(routerReplace).not.toHaveBeenCalled()
  })
})

describe('extending a plan that still runs', () => {
  const EXTENDING = viewWith(null, {
    choices: [{ months: 3, amount_minor: 120_000, currency: 'IDR', first_day: '2027-02-04', ends_on: '2027-05-03' }],
  })
  const PAID = summaryWith(planToday('paid', '2027-02-03'))

  async function pressExtend(summary: PlanSummary) {
    const page = await pageWith(summary, EXTENDING)
    const signUp = vi.spyOn(api, 'postJson').mockResolvedValue(requestIn('waiting_payment'))
    await page.get('[data-test=plan-sign-up]').trigger('submit')
    return { page, signUp }
  }

  it('says Perpanjang under the plan’s card, with no sign-up card in the other column', async () => {
    const page = await pageWith(PAID, EXTENDING)
    expect(page.get('[data-test=plan-offers] [data-test=plan-sign-up] h3').text()).toBe('Extend Pribadi')
    expect(page.get('[data-test=plan-sign-up-button]').text()).toBe('Extend')
    expect(page.find('[data-test=plan-step-choose]').exists()).toBe(false)
  })

  it('asks first, with until when it runs and the new days', async () => {
    const { page, signUp } = await pressExtend(PAID)
    expect(page.text()).toContain('Your plan is still active until 3 Feb 2027. Are you sure you want to extend it?')
    expect(page.get('[data-test=plan-extend-days]').text()).toBe(
      'The extra 3 months start 4 Feb 2027 and run until 3 May 2027.',
    )
    expect(signUp).not.toHaveBeenCalled()
    await page.get('[data-test=confirm]').trigger('click')
    expect(signUp).toHaveBeenCalledWith('/api/plan/request', { plan: 'pribadi', months: 3 })
  })

  it('asks the free month in its own words', async () => {
    const { page } = await pressExtend(summaryWith(planToday('free_month', '2027-02-03')))
    expect(page.text()).toContain('Your free month still runs until 3 Feb 2027.')
  })

  it('asks as for a paid plan when paid days already follow the free month', async () => {
    const { page } = await pressExtend(summaryWith(paidAhead()))
    expect(page.text()).toContain('Your plan is still active until 3 Mar 2027.')
    expect(page.get('[data-test=plan-starts-after]').text()).toBe('The months you pay for are added after 3 Mar 2027.')
  })

  it('opens nothing on Batal', async () => {
    const { page, signUp } = await pressExtend(PAID)
    const cancel = page.findAll('[data-test=confirm-box] button').find((button) => button.text() === 'Cancel')
    await cancel?.trigger('click')
    expect(page.find('[data-test=confirm-box]').exists()).toBe(false)
    expect(signUp).not.toHaveBeenCalled()
  })

  it('asks nobody whose plan has ended', async () => {
    for (const summary of [EXTRA_DAYS, summaryWith(UNPAID)]) {
      const { page, signUp } = await pressExtend(summary)
      await flushPromises()
      expect(page.find('[data-test=confirm-box]').exists()).toBe(false)
      expect(signUp).toHaveBeenCalledTimes(1)
      vi.restoreAllMocks()
    }
  })
})
