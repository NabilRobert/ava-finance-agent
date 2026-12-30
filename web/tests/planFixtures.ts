// Made-up answers for the Paket page's tests (D135): Ava's plan summary and request view, as
// lib/plan.ts types them. The account to pay to is an obviously fake sample.
import type { LengthChoice, PayTo, PlanOffer, PlanRequest, PlanRequestView, PlanSummary, PlanToday } from '@/lib/plan'

export const FAKE_PAY_TO: PayTo = {
  number: '0012003400',
  name: 'Contoh Pemilik',
  provider: 'Bank Contoh',
  qr_url: null,
}

const PRIBADI_MONTH_MINOR = 40_000 // the approved price (Rp40.000 a month)

// Ava's lengths once a plan has ended: no dates, as they depend on the day of approval.
export const CHOICES: LengthChoice[] = [1, 3, 6, 12].map((months) => ({
  months,
  amount_minor: PRIBADI_MONTH_MINOR * months,
  currency: 'IDR',
  first_day: null,
  ends_on: null,
}))

export const CATALOGUE: PlanOffer[] = [
  {
    name: 'pribadi',
    price_minor: 40000,
    currency: 'IDR',
    limits: {
      ai_questions: 300,
      question_window: 'month',
      ai_questions_per_day: 30,
      ai_questions_a_day_after: 3,
      receipts_per_month: 100,
    },
  },
]

// The days Ava works out from a plan's end (src/ava/plans/unpaid.py): 3 extra days, then
// frozen, and deleted 30 days after the first frozen day.
const FROZEN_AFTER_DAYS = 4
const DELETED_AFTER_DAYS = 34

function daysAfter(isoDate: string, days: number): string {
  const day = new Date(`${isoDate}T00:00:00Z`)
  day.setUTCDate(day.getUTCDate() + days)
  return day.toISOString().slice(0, isoDate.length)
}

// Someone still in the free month, which ends on 3 February, with a month already paid for
// after it: Ava's ends_on is the last paid day.
export const paidAhead = (): PlanToday => ({
  ...planToday('free_month', '2027-03-03'),
  free_month_ends_on: '2027-02-03',
})

export function planToday(reason: PlanToday['reason'], endsOn: string | null, today = '2027-01-10'): PlanToday {
  return {
    plan: 'pribadi',
    reason,
    ends_on: endsOn,
    // Past, but for someone still in it.
    free_month_ends_on: reason === 'free_month' ? endsOn : endsOn && '2026-12-31',
    frozen_on: endsOn && daysAfter(endsOn, FROZEN_AFTER_DAYS),
    deleted_on: endsOn && daysAfter(endsOn, DELETED_AFTER_DAYS),
    is_proof_waiting: false,
    is_test_user: reason === 'test_user',
    today,
  }
}

// Frozen for not paying (D160): the free month ended on 31 December.
export const UNPAID = planToday('unpaid', '2026-12-31')
// The same days while their proof is checked: Ava keeps the reason, but nothing is frozen.
export const UNPAID_BUT_CHECKED: PlanToday = { ...UNPAID, is_proof_waiting: true }
export const TEST_USER = planToday('test_user', null)

export function summaryWith(plan: PlanToday): PlanSummary {
  return {
    ...plan,
    questions: { used: 2, left: 1, back_on: '2027-01-11' },
    questions_today: { used: 2, left: 1, back_on: '2027-01-11' },
    receipts: { used: 4, left: 6, back_on: '2027-02-01' },
    plans: CATALOGUE,
    reminder: null,
    money_back_working_days: 7,
    payment_check_working_days: { fewest: 1, most: 2 },
  }
}

export function requestIn(state: PlanRequest['state'], changes: Partial<PlanRequest> = {}): PlanRequest {
  return {
    request_id: 'request-1',
    plan: 'pribadi',
    months: 3,
    amount_minor: 120000,
    currency: 'IDR',
    state,
    created_at: '2027-01-09T08:00:00Z',
    reject_reason: null,
    code: null,
    starts_by: null,
    first_day: null,
    active_until: null,
    returned_at: null,
    proofs_left: 3,
    ...changes,
  }
}

export function viewWith(request: PlanRequest | null, changes: Partial<PlanRequestView> = {}): PlanRequestView {
  const isUnpaid = request !== null && ['waiting_payment', 'rejected'].includes(request.state)
  return {
    request,
    has_email: true,
    has_username: true,
    contact_number: '+6281200000001', // made up
    suggested_number: null,
    can_remove_number: request === null,
    can_pay: true,
    pay_to: isUnpaid ? FAKE_PAY_TO : null,
    choices: CHOICES,
    ...changes,
  }
}
