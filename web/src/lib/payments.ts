// The admin's Pembayaran section (D136): Ava's list of plan requests and the admin's
// decisions on them, through /api/admin/payments. A request is the same shape the Paket page
// reads (lib/plan.ts); which actions a request offers is worked out here, so it can be tested
// without a page. Ava checks every action again and refuses one that no longer fits.
import { getJson, postJson } from './api'
import type { PayTo, PlanName, PlanRequest, RequestState } from './plan'

export const PAYMENT_VIEWS = ['waiting', 'ending', 'history'] as const
export type PaymentView = (typeof PAYMENT_VIEWS)[number]
export type PaymentChannel = 'telegram' | 'whatsapp' | 'web'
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
}

export interface PaymentList {
  items: PaymentItem[]
  next: string | null // send it as `before` for older ones; null at the end
  pay_to: PayTo | null // as people see it; null: not filled in on the server
}

export interface PaymentQuery {
  view: PaymentView
  search: string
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
export function whoIs(item: PaymentItem): string {
  const parts = [item.display_name, item.username ? `@${item.username}` : null, item.tag]
  return parts.filter((part): part is string => part !== null && part !== '').join(' · ')
}

export const isPhotoProof = (proof: Proof): boolean => proof.media_type.startsWith('image/')

export const proofUrl = (requestId: string, proof: Proof): string =>
  `/api/admin/payments/${requestId}/proofs/${proof.proof_id}`

export const loadPayments = (query: PaymentQuery): Promise<PaymentList> =>
  getJson<PaymentList>('/api/admin/payments', { view: query.view, q: query.search, before: query.before })

export interface Decided {
  request: PlanRequest
}

export const decidePayment = (requestId: string, action: Exclude<PaymentAction, 'reject'>): Promise<Decided> =>
  postJson<Decided>(`/api/admin/payments/${requestId}/${action}`)

export const rejectPayment = (requestId: string, reason: string): Promise<Decided> =>
  postJson<Decided>(`/api/admin/payments/${requestId}/reject`, { reason })
