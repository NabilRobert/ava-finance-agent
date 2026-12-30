// What the Paket page works out without a page (D135): which step a request is at, how the plan
// stands, and that the menu offers Paket only while plans are on.
import { describe, expect, it } from 'vitest'
import { listedFor, mayOpen, MORE, PAGES, SIDEBAR } from '@/lib/pages'
import { codeMessage, lastExtraDay, planStanding, planStep, warnsOfFreeze } from '@/lib/plan'
import { unpaidDays } from '@/lib/ownPlan'
import { TEST_USER, planToday, requestIn, summaryWith, viewWith } from './planFixtures'

const PERSON = { isApproved: true, isAdmin: false }
const PLAN_PAGE = PAGES.find((page) => page.name === 'plan')!

describe('the step the Paket page shows', () => {
  it.each(['waiting_payment', 'proof_sent', 'rejected', 'approved'] as const)(
    'is the request state %s while it is open',
    (state) => {
      expect(planStep(viewWith(requestIn(state)), false, false)).toBe(state)
    },
  )

  it.each(['active', 'cancelled', 'undone'] as const)('offers the sign-up again after a %s request', (state) => {
    expect(planStep(viewWith(requestIn(state)), false, false)).toBe('choose')
  })

  it('asks for an email first, before anything about paying', () => {
    expect(planStep(viewWith(null, { has_email: false, can_pay: false }), false, false)).toBe('needs_email')
  })

  it('asks for a Yosan username once there is an email, before anything about paying', () => {
    const view = viewWith(null, { has_username: false, can_pay: false })
    expect(planStep(view, false, false)).toBe('needs_username')
    const noNumber = { contact_number: null }
    expect(planStep(viewWith(null, noNumber), false, false)).toBe('choose') // asked at Daftar, not before
    expect(planStep({ ...view, has_email: false }, false, false)).toBe('needs_email')
  })

  it('says paying is not available when the server has no bank details', () => {
    expect(planStep(viewWith(null, { can_pay: false }), false, false)).toBe('cannot_pay')
  })

  it('only lets a frozen person look, whatever their request', () => {
    expect(planStep(viewWith(requestIn('approved', { code: '12345' })), true, false)).toBe('frozen')
    expect(planStep(viewWith(null), true, false)).toBe('frozen')
  })

  it('asks a test user for nothing, but still shows a request they opened', () => {
    expect(planStep(viewWith(null), false, true)).toBe('nothing_to_pay')
    expect(planStep(viewWith(requestIn('proof_sent')), false, true)).toBe('proof_sent')
  })
})

describe('how the plan stands', () => {
  it('reads a paid plan ending within the week as ending soon', () => {
    expect(planStanding(planToday('paid', '2027-01-16'))).toBe('ending_soon')
  })

  it('reads a paid plan a week or more away as active', () => {
    expect(planStanding(planToday('paid', '2027-01-17'))).toBe('active')
  })

  it.each(['free_month', 'grace', 'unpaid', 'test_user'] as const)('reads %s as itself', (reason) => {
    expect(planStanding(planToday(reason, '2027-01-20'))).toBe(reason)
  })

  it.each(['grace', 'unpaid'] as const)('puts a proof being checked before %s', (reason) => {
    expect(planStanding({ ...planToday(reason, '2027-01-08'), payment_waiting: 'check' })).toBe('proof_waiting')
  })

  it.each(['grace', 'unpaid'] as const)(
    'calls a payment approved past the end approved, not checked (%s)',
    (reason) => {
      const opened = { ...planToday(reason, '2027-01-08'), payment_waiting: 'start' as const }
      expect(planStanding(opened)).toBe('approved')
      expect(unpaidDays(summaryWith(opened))).toBeNull() // no banner, no closed pages (bug 287)
      expect(warnsOfFreeze(opened)).toBe(false)
    },
  )

  it('names the last extra day, the day before the freeze', () => {
    expect(lastExtraDay(planToday('grace', '2027-02-28'))).toBe('2027-03-03')
    expect(lastExtraDay(TEST_USER)).toBeNull()
  })

  it('warns of the freeze near an end, but not while a proof waits or months are paid', () => {
    const grace = planToday('grace', '2027-01-08')
    expect(warnsOfFreeze(grace)).toBe(true)
    expect(warnsOfFreeze({ ...grace, payment_waiting: 'check' })).toBe(false)
    expect(warnsOfFreeze(planToday('paid', '2027-06-30'))).toBe(false)
    expect(warnsOfFreeze(TEST_USER)).toBe(false)
  })
})

describe('the Paket menu item', () => {
  it('is listed and opens only while plans are on', () => {
    expect(listedFor(PERSON, SIDEBAR).map((page) => page.name)).not.toContain('plan')
    expect(listedFor(PERSON, MORE).map((page) => page.name)).not.toContain('plan')
    expect(mayOpen(PLAN_PAGE, PERSON)).toBe(false)
    expect(listedFor({ ...PERSON, hasPlans: true }, SIDEBAR).map((page) => page.name)).toContain('plan')
    expect(listedFor({ ...PERSON, hasPlans: true }, MORE).map((page) => page.name)).toContain('plan')
    expect(mayOpen(PLAN_PAGE, { ...PERSON, hasPlans: true })).toBe(true)
  })
})

it('writes the code as the whole message the chats take', () => {
  expect(codeMessage('12345')).toBe('PAKET 12345')
})
