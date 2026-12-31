// The Paket page's calls and shapes (D135): the person's plan and what it has used (GET
// /api/plan, Ava's S1 part) and their request for a paid plan (/api/plan/request, Ava's
// payments, part P). Every number and price comes from these answers; the page only words
// them. Which step the page shows is worked out here, so it can be tested without a page.
import { i18n } from '@/i18n'
import { deleteJson, getJson, postForm, postJson } from './api'

export type PlanName = 'pribadi'
export type QuestionWindow = 'day' | 'month'
// Why the person is on their plan today (src/ava/plans/plan_on.py: PlanToday.reason).
// D160: 'grace' is the extra days after the end, 'unpaid' the days after those. An unpaid
// account is frozen, unless a payment waits (payment_waiting): read planStanding, not this.
export type PlanReason = 'paid' | 'free_month' | 'grace' | 'unpaid' | 'test_user'

// One plan's numbers, as Ava's catalogue gives them (src/ava/api/plan.py: PlanLimitsJson).
export interface PlanLimits {
  ai_questions: number // in each question_window
  question_window: QuestionWindow
  ai_questions_per_day: number // the daily ceiling
  ai_questions_a_day_after: number // a day once the window's are used, until it restarts; 0: none
  receipts_per_month: number
}

export interface PlanOffer {
  name: PlanName
  price_minor: number // a month's price
  currency: string
  limits: PlanLimits
}

// What a count has used and has left, and the person's day it starts again (YYYY-MM-DD).
export interface Use {
  used: number
  left: number
  back_on: string
}

// The plan today (src/ava/api/plan.py: PlanResponse). Ava answers 404 while plans are off.
export interface PlanToday {
  plan: PlanName
  reason: PlanReason
  // The last day of the free month or the paid plan, paid days that follow on without a gap
  // included; null for a test user.
  ends_on: string | null
  free_month_ends_on: string | null // the free month's own last day; null for a test user
  // The first day frozen for not paying, if nothing more is paid (D160); past while unpaid.
  // Null for a test user.
  frozen_on: string | null
  // The day the account is then deleted. Null for a test user too, and while unpaid when Ava
  // has no day to name (the deletion is held, say): the words then leave it out.
  deleted_on: string | null
  // Bug 276: 'check', a proof the admin has yet to look at; 'start', approved and its days
  // still to come. Either stops the freeze and the deletion, also if unpaid. Null: nothing waits.
  payment_waiting: 'check' | 'start' | null
  is_test_user: boolean // never pays, and is never frozen or deleted for not paying
  today: string // the person's own day, so "ends in 3 days" counts as Ava does
}

// The reminders a plan's end brings (D137, D160): daily from 3 days before the end to the last
// extra day, once more 7 days before the deletion, and the good news that a plan began or a
// frozen account is open again. Each channel words them itself.
export type ReminderKind =
  'ends_soon' | 'last_day' | 'extra_day' | 'last_extra_day' | 'before_deletion' | 'plan_started' | 'active_again'

export interface PlanReminder {
  kind: ReminderKind
  ends_on: string // the plan's last day, on the person's clock
  frozen_on: string // the first day frozen for not paying, if nothing more is paid
  // The day the account and its data are deleted; null only for a kind that doesn't name it.
  deleted_on: string | null
}

export interface WorkingDays {
  fewest: number
  most: number
}

export interface PlanSummary extends PlanToday {
  questions: Use // over the plan's window: this month on Pribadi
  questions_today: Use // within the daily ceiling
  receipts: Use // this month
  plans: PlanOffer[]
  reminder: PlanReminder | null // the newest one not closed on the web yet (D138); null: none
  money_back_working_days: number // how soon money is sent back (v11, D146): Ava's one number
  payment_check_working_days: WorkingDays // a proof's usual check time (v11): Ava's one range
}

export type RequestState =
  'waiting_payment' | 'proof_sent' | 'rejected' | 'approved' | 'active' | 'cancelled' | 'undone'

export interface PlanRequest {
  request_id: string
  plan: PlanName
  months: number
  amount_minor: number // price x months, fixed when the request was made
  currency: string
  state: RequestState
  created_at: string
  reject_reason: string | null // the admin's short reason, only while rejected
  code: string | null // the 5 digits, only while approved
  starts_by: string | null // the plan starts by itself on this day, once approved
  first_day: string | null // the first paid day; null before approval and after an undo
  active_until: string | null // the paid period's last day, once active
  returned_at: string | null // an extra payment sent back; null: nothing was
  proofs_left: number // files this try can still take (Tolak starts again)
}

// Where to pay: all three or none (null). Never kept, logged or put in a URL.
export interface PayTo {
  number: string
  name: string
  provider: string
  qr_url: string | null // null until a merchant QRIS exists: shows nothing
}

// One length a sign-up can be (the catalogue's SIGN_UP_MONTHS: 1, 3, 6 or 12), with what it
// costs and, for someone whose plan still runs, the days approving it today would give.
export interface LengthChoice {
  months: number
  amount_minor: number
  currency: string
  first_day: string | null // null once the plan has ended: it depends on the day of approval
  ends_on: string | null // as first_day
}

export interface PlanRequestView {
  request: PlanRequest | null // the open request; null when there is none
  has_email: boolean
  has_username: boolean // false: no Yosan username yet, so it's asked for before a sign-up (D144)
  contact_number: string | null // as +62…; null: none given, so Daftar asks for one (D153)
  suggested_number: string | null // WhatsApp's, to confirm; null: it gave none, or one is given
  can_remove_number: boolean // false while they use or pay for a paid plan, or have none
  can_pay: boolean // false: bank details missing on the server, so no sign-up yet
  pay_to: PayTo | null // only with an open, unpaid request
  choices: LengthChoice[] // Ava's lengths, in order; the web keeps no list of its own
}

export type ActivationStatus = 'active' | 'wrong_code' | 'no_code' | 'already_active'

// A plan's name as people read it in a sentence ("Pribadi"): Ava sends it in lower
// case, as its key, and the names are the same in every language.
export const planTitle = (name: PlanName): string => name.charAt(0).toUpperCase() + name.slice(1)

const MONTHS_IN_A_YEAR = 12

// A length as people read it: "3 bulan", but 12 months is "1 tahun", so it's easy to check.
export function lengthText(months: number): string {
  if (months === MONTHS_IN_A_YEAR) return i18n.global.t('plan.choose.year')
  return i18n.global.t('plan.choose.monthsOption', { n: months }, months)
}

export const ENDING_SOON_DAYS = 7 // a paid plan within a week of its end reads "ending soon"
// The word the chats take before the code, in every language (part C reads "PAKET 12345").
export const CODE_WORD = 'PAKET'
const OPEN_STATES: readonly RequestState[] = ['waiting_payment', 'proof_sent', 'rejected', 'approved']

export const readPlan = (): Promise<PlanSummary> => getJson<PlanSummary>('/api/plan')
export const readPlanRequest = (): Promise<PlanRequestView> => getJson<PlanRequestView>('/api/plan/request')
export const startRequest = (plan: PlanName, months: number): Promise<PlanRequest> =>
  postJson<PlanRequest>('/api/plan/request', { plan, months })
export const cancelRequest = (): Promise<PlanRequest> => deleteJson<PlanRequest>('/api/plan/request')
export interface Activation {
  status: ActivationStatus
  active_until: string | null
}

// The web's Aktifkan: no digits, as the signed-in page already shows whose code it is.
export const activateNow = (): Promise<Activation> =>
  postJson<Activation>('/api/plan/request/activation', { code: null })

export function sendProof(file: File): Promise<PlanRequest> {
  const form = new FormData()
  form.append('file', file)
  return postForm<PlanRequest>('/api/plan/request/proofs', form)
}

// What the person sends in a chat to start the plan: "PAKET 12345".
export function codeMessage(code: string): string {
  return `${CODE_WORD} ${code}`
}

// The step the page shows. Frozen people may look and cancel only (an approved plan still
// starts by itself), so they never get a way to sign up, send a proof or press Aktifkan. That
// is the freeze they asked for (D102): someone frozen for not paying (D160) takes every step,
// as paying opens the account. A test user has nothing to pay, so no step unless a request is
// open. A closed request (active, cancelled, undone) is no step at all.
export type OpenState = 'waiting_payment' | 'proof_sent' | 'rejected' | 'approved'
export type PlanStep =
  'needs_email' | 'needs_username' | 'cannot_pay' | 'choose' | 'frozen' | 'nothing_to_pay' | OpenState

// Paket's card for the contact number (D153): there for whoever has given one, and to ask
// someone who has paid or has a request open from before it was asked. Anyone else meets the
// question only once they press Daftar (PlanPage). Never for someone frozen without one: a
// Freeze refuses a first number, and still lets them change or remove the one they gave.
export function showsContactNumber(view: PlanRequestView, step: PlanStep, today: PlanToday): boolean {
  if (view.contact_number !== null) return true
  const isPaying = today.reason === 'paid' || today.reason === 'grace'
  return step !== 'frozen' && (isPaying || (view.request !== null && isOpen(view.request.state)))
}

function isOpen(state: RequestState): state is OpenState {
  return OPEN_STATES.includes(state)
}

export function planStep(view: PlanRequestView, isFrozen: boolean, isTestUser: boolean): PlanStep {
  if (isFrozen) return 'frozen'
  if (view.request && isOpen(view.request.state)) return view.request.state
  if (isTestUser) return 'nothing_to_pay'
  if (!view.has_email) return 'needs_email'
  if (!view.has_username) return 'needs_username' // after the email, as Ava's sign-up asks
  return view.can_pay ? 'choose' : 'cannot_pay'
}

const MS_PER_DAY = 24 * 60 * 60 * 1000

function daysBetween(fromDay: string, toDay: string): number {
  return Math.round((Date.parse(toDay) - Date.parse(fromDay)) / MS_PER_DAY)
}

// How the plan stands today, for the card at the top: paid and ending within the week reads
// as "ending soon", so the person can sign up again before it lapses. Past the end, a proof
// being checked comes before the reason, as it keeps the account open.
export type PlanStanding =
  'free_month' | 'active' | 'ending_soon' | 'grace' | 'proof_waiting' | 'approved' | 'unpaid' | 'test_user'

// Still in the free month, with days already paid for after it: `ends_on` is their last day,
// so every text about it is the paid plan's. Calling it the free month's would be wrong.
function doPaidDaysFollow(plan: PlanToday): boolean {
  if (plan.reason !== 'free_month' || !plan.ends_on || !plan.free_month_ends_on) return false
  return plan.ends_on > plan.free_month_ends_on // both YYYY-MM-DD, so text order is day order
}

// Whether `ends_on` is the end of the free month and of nothing else.
export const isOnlyFreeMonth = (plan: PlanToday): boolean => plan.reason === 'free_month' && !doPaidDaysFollow(plan)

export function planStanding(plan: PlanToday): PlanStanding {
  const isPastTheEnd = plan.reason === 'grace' || plan.reason === 'unpaid'
  // Past the end a payment that waits holds the account: a proof still checked, or one approved
  // whose days are to come, which opened it (bug 287). Neither is frozen, nor warned of it.
  if (isPastTheEnd && plan.payment_waiting === 'check') return 'proof_waiting'
  if (isPastTheEnd && plan.payment_waiting === 'start') return 'approved'
  if (plan.reason !== 'paid' && !doPaidDaysFollow(plan)) return plan.reason
  const isEndingSoon = plan.ends_on !== null && daysBetween(plan.today, plan.ends_on) < ENDING_SOON_DAYS
  return isEndingSoon ? 'ending_soon' : 'active'
}

export function daysLeft(plan: PlanToday): number | null {
  return plan.ends_on === null ? null : daysBetween(plan.today, plan.ends_on)
}

// The last of the extra days: the day before the freeze.
export function lastExtraDay(plan: PlanToday): string | null {
  if (plan.frozen_on === null) return null
  return new Date(Date.parse(plan.frozen_on) - MS_PER_DAY).toISOString().slice(0, 'YYYY-MM-DD'.length)
}

// Whether the page says what not paying leads to: while an end is near or the free month runs.
// Not beside months already paid, nor while a proof is checked, as nothing happens then.
export function warnsOfFreeze(plan: PlanToday): boolean {
  const warned: PlanStanding[] = ['free_month', 'ending_soon', 'grace']
  return plan.frozen_on !== null && plan.payment_waiting === null && warned.includes(planStanding(plan))
}
