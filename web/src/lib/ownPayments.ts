// A person's own payments on Paket (D132, D135): what they signed up and paid for, newest first,
// with the proofs they sent, through /api/plan/payments. Ava works out each one's state and,
// once it is on, where its paid days stand; here they become one badge, so the list and its
// tests agree. Never the account to pay to: Ava doesn't send it here.
import { ref } from 'vue'
import { getJson } from './api'
import type { Proof, Standing } from './payments'
import type { PlanName, RequestState } from './plan'

export interface OwnProof extends Proof {
  sent_at: string
}

export interface OwnPayment {
  request_id: string
  plan: PlanName
  months: number
  amount_minor: number
  currency: string
  state: RequestState
  standing: Standing | null // null unless state is "active"
  created_at: string
  proof_sent_at: string | null // the first proof; null: none was sent
  decided_at: string | null // approved, rejected, cancelled or undone; null: not yet
  reject_reason: string | null // null unless rejected
  returned_at: string | null // null: nothing was sent back
  first_day: string | null // the paid days; null before approval and after an undo
  last_day: string | null
  code: string | null // the payment's number for people; null unless approved or active
  proofs: OwnProof[] // oldest first
  proofs_removed: boolean // some were sent, and are gone since their year is over
}

export interface OwnPayments {
  items: OwnPayment[]
  next: string | null // send it as `before` for older ones; null at the end
}

// What the line's badge says. "starts" carries its first day; the rest are words alone.
export type PaymentBadge =
  | { kind: 'active' | 'ended' | 'waiting' | 'checking' | 'rejected' | 'returned' | 'cancelled' }
  | { kind: 'starts'; date: string }

const BADGE_OF_STATE: Record<RequestState, PaymentBadge['kind']> = {
  waiting_payment: 'waiting',
  proof_sent: 'checking',
  rejected: 'rejected',
  approved: 'starts',
  active: 'active',
  cancelled: 'cancelled',
  undone: 'cancelled',
}

// Money sent back says so above all else; a plan that is on says where its days stand.
export function badgeOf(payment: OwnPayment): PaymentBadge {
  if (payment.returned_at) return { kind: 'returned' }
  const kind = payment.state === 'active' ? standingBadge(payment) : BADGE_OF_STATE[payment.state]
  if (kind !== 'starts') return { kind }
  return payment.first_day ? { kind, date: payment.first_day } : { kind: 'waiting' }
}

function standingBadge(payment: OwnPayment): PaymentBadge['kind'] {
  if (payment.standing === 'upcoming') return 'starts'
  return payment.standing === 'ended' ? 'ended' : 'active'
}

export type Decision = 'approved' | 'rejected' | 'cancelled' | 'undone'

// What was decided on `decided_at`, which names that day's line; null while nothing is.
export function decisionOf(state: RequestState): Decision | null {
  if (state === 'approved' || state === 'active') return 'approved'
  if (state === 'rejected' || state === 'cancelled' || state === 'undone') return state
  return null
}

export const ownProofsBase = (requestId: string): string => `/api/plan/payments/${requestId}/proofs`

export const loadOwnPayments = (before: string | null): Promise<OwnPayments> =>
  getJson<OwnPayments>('/api/plan/payments', { before })

// The history's list: a page at a time, older ones added under it. A failed load keeps what is
// shown, so a retry never empties the list, and the retry asks again for what failed.
export function useOwnPayments() {
  const items = ref<OwnPayment[]>([])
  const next = ref<string | null>(null)
  const isLoading = ref(false)
  const hasFailed = ref(false)
  let wasOlder = false // what the last load asked for, so a retry asks for it again

  async function load(older = false): Promise<void> {
    wasOlder = older
    isLoading.value = true
    hasFailed.value = false
    try {
      const page = await loadOwnPayments(older ? next.value : null)
      items.value = older ? [...items.value, ...page.items] : page.items
      next.value = page.next
    } catch {
      hasFailed.value = true
    } finally {
      isLoading.value = false
    }
  }

  return { items, next, isLoading, hasFailed, load, retry: () => load(wasOlder) }
}
