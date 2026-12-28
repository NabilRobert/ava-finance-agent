// The admin's Pembayaran section (D136): Ava's list of plan requests and the admin's
// decisions on them, through /api/admin/payments. A request is the same shape the Paket page
// reads (lib/plan.ts); which actions a request offers is worked out here, so it can be tested
// without a page. Ava checks every action again and refuses one that no longer fits. The two
// lists and Semua's filters are fixed sets here, so the page's menus and the params follow them.
import { reactive } from 'vue'
import { getJson, postJson } from './api'
import type { PayTo, PlanName, PlanRequest, RequestState } from './plan'

// Menunggu (what needs a decision) comes first and is the default; Semua is every request.
export const PAYMENT_VIEWS = ['waiting', 'all'] as const
export type PaymentView = (typeof PAYMENT_VIEWS)[number]
export const PAYMENT_CHANNELS = ['telegram', 'whatsapp', 'web'] as const
export type PaymentChannel = (typeof PAYMENT_CHANNELS)[number]
// Semua's filters, as Ava's /api/admin/payments takes them; Ava decides what each one matches.
export const PAYMENT_STATUSES = ['active', 'inactive', 'waiting_payment', 'proof_sent', 'rejected', 'approved'] as const
export type PaymentStatus = (typeof PAYMENT_STATUSES)[number]
export const PAYMENT_TIMES = ['begun', 'ends_week', 'ends_month'] as const
export type PaymentTime = (typeof PAYMENT_TIMES)[number]
// Where an active request's paid days stand today: running, still to come (it was paid ahead),
// or past.
export type Standing = 'active' | 'upcoming' | 'ended'
export type PaymentAction = 'approve' | 'reject' | 'undo' | 'returned'
export const MAX_REJECT_REASON_CHARS = 200 // as Ava's payment_tables, which checks again

export interface Proof {
  proof_id: string
  media_type: string // a photo opens in the page; a PDF only downloads
}

export interface PaymentItem {
  request: PlanRequest // its code is always null, here and after an action (bugs 170, 176)
  tag: string // the short tag Proses Yosan shows
  display_name: string | null // null: hidden by the agreement they accepted, or none
  username: string | null // null: hidden, or their Telegram has no @name
  channel: PaymentChannel
  plan_now: PlanName | null // null while plans are off
  proofs: Proof[]
  // The last paid day if approved now; null once it can't be approved. Someone on Gratis who
  // sends the code sooner ends sooner, so for them it's the latest day, not a fixed one.
  ends_on_if_approved: string | null
  standing: Standing | null // null unless request.state is "active"
}

export interface PaymentList {
  items: PaymentItem[]
  next: string | null // send it as `before` for older ones; null at the end
  pay_to: PayTo | null // as people see it; null: not filled in on the server
}

// Each filter's '' is "every": every status, any time, every chat.
export interface PaymentFilters {
  status: PaymentStatus | ''
  when: PaymentTime | ''
  channel: PaymentChannel | ''
}
export const NO_FILTERS: Readonly<PaymentFilters> = { status: '', when: '', channel: '' }
// The param names are the fields' names.
const FILTER_PARAMS = ['status', 'when', 'channel'] as const satisfies readonly (keyof PaymentFilters)[]

export const isFiltering = (filters: PaymentFilters): boolean => FILTER_PARAMS.some((name) => filters[name] !== '')

export interface PaymentQuery {
  view: PaymentView
  search: string
  filters: PaymentFilters
  before: string | null // the last request already shown; null starts at the newest
}

// Setujui: before the plan is paid for. Tolak: only once a proof waits. Batalkan: once it is
// approved. Dikembalikan: once, after money may have arrived (src/ava/payments/decisions.py).
const APPROVABLE: readonly RequestState[] = ['waiting_payment', 'proof_sent', 'rejected']
const UNDOABLE: readonly RequestState[] = ['approved', 'active']

export function actionsFor(request: PlanRequest): PaymentAction[] {
  const actions: PaymentAction[] = []
  if (APPROVABLE.includes(request.state)) actions.push('approve')
  if (request.state === 'proof_sent') actions.push('reject')
  if (UNDOABLE.includes(request.state)) actions.push('undo')
  if (request.returned_at === null && request.state !== 'waiting_payment') actions.push('returned')
  return actions
}

// Who the admin is looking at: the name and @username when the agreement shows them, and
// always the tag, which is all a hidden person has.
export function whoIs(item: Pick<PaymentItem, 'display_name' | 'username' | 'tag'>): string {
  const parts = [item.display_name, item.username ? `@${item.username}` : null, item.tag]
  return parts.filter((part): part is string => part !== null && part !== '').join(' · ')
}

export const isPhotoProof = (proof: Proof): boolean => proof.media_type.startsWith('image/')

export const adminProofsBase = (requestId: string): string => `/api/admin/payments/${requestId}/proofs`

type PaymentParams = Record<string, string | null>

// A filter left on "every" isn't sent. Menunggu takes no filters (Ava refuses status and when
// there), and the page hides them there, so none is sent with it: a hidden filter would narrow
// the list with nothing on screen saying so.
function paymentParams(query: PaymentQuery): PaymentParams {
  const params: PaymentParams = { view: query.view, q: query.search, before: query.before }
  if (query.view === 'waiting') return params
  for (const name of FILTER_PARAMS) {
    const value = query.filters[name]
    if (value !== '') params[name] = value
  }
  return params
}

export const loadPayments = (query: PaymentQuery): Promise<PaymentList> =>
  getJson<PaymentList>('/api/admin/payments', paymentParams(query))

export interface Decided {
  request: PlanRequest
}

export const decidePayment = (requestId: string, action: Exclude<PaymentAction, 'reject'>): Promise<Decided> =>
  postJson<Decided>(`/api/admin/payments/${requestId}/${action}`)

export const rejectPayment = (requestId: string, reason: string): Promise<Decided> =>
  postJson<Decided>(`/api/admin/payments/${requestId}/reject`, { reason })

// The count beside Pembayaran in the menu (D141): requests with a proof that wait for Setujui
// or Tolak. Asked on each page change and after each decision; a failed count keeps the last.
export const paymentsState = reactive({ waitingProofs: 0 })

export async function loadWaitingProofs(): Promise<void> {
  const answer = await getJson<{ waiting: number }>('/api/admin/payments/waiting-proofs')
  paymentsState.waitingProofs = answer.waiting
}
