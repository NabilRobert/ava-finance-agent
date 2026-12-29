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

// Ava's lengths as a Gratis person gets them: no dates, as they depend on the day of approval.
export const CHOICES: LengthChoice[] = [1, 3, 6, 12].map((months) => ({
  months,
  amount_minor: PRIBADI_MONTH_MINOR * months,
  currency: 'IDR',
  first_day: null,
  ends_on: null,
}))

export const CATALOGUE: PlanOffer[] = [
  {
    name: 'gratis',
    price_minor: 0,
    currency: 'IDR',
    limits: {
      ai_questions: 3,
      question_window: 'day',
      ai_questions_per_day: 3,
      ai_questions_a_day_after: 0,
      receipts_per_month: 10,
    },
  },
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

export function planToday(reason: PlanToday['reason'], endsOn: string | null, today = '2027-01-10'): PlanToday {
  return { plan: reason === 'gratis' ? 'gratis' : 'pribadi', reason, ends_on: endsOn, today }
}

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
