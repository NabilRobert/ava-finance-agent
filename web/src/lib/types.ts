// The shapes the web back end returns: Ava's answers, passed through unchanged.

export type ApprovalStatus = 'pending' | 'approved' | 'declined'

export interface Me {
  signed_in: boolean
  status?: ApprovalStatus
  is_admin?: boolean
  csrf_token?: string
  bot_username: string | null
  bot_id: string | null
}

export interface Entry {
  entry_id: string
  transaction_name: string
  amount_minor: number
  currency: string
  occurred_on: string
  direction: 'spending' | 'income'
  category: string | null
}

export interface EntryList {
  entries: Entry[]
  // Minor units per direction, then per currency: { spending: { IDR: 350000 } }.
  totals_minor_units: Record<string, Record<string, number>>
  is_truncated: boolean
}

export type DraftStatus = 'draft' | 'choose_amount' | 'not_an_entry' | 'sensitive_number' | 'unreadable' | 'refused'

export interface Draft {
  status: DraftStatus
  draft_id?: string
  transaction_name?: string
  amount_minor?: number | null
  amount_choices?: number[] | null
  currency?: string
  direction?: string
  category?: string | null
  // What the category may be changed to; the bot offers the same list (D31).
  category_choices?: string[]
  occurred_on?: string
  reason?: string
  why?: string
}

export interface SavedEntry extends Entry {
  status: string
}

export interface MonthTotal {
  month: string // YYYY-MM
  direction: string
  currency: string
  total_minor: number
}

export interface Business {
  business_id: string
  name: string
  role: 'owner' | 'member'
  business_status: ApprovalStatus
  membership_status: ApprovalStatus
}

export interface WaitingUser {
  user_id: string
  display_name: string
  username: string | null
  requested_at: string
}

export interface WaitingBusiness {
  business_id: string
  name: string
  requested_at: string
}

export interface WaitingMember extends WaitingUser {
  business_id: string
  business_name: string
}

export interface Approvals {
  users: WaitingUser[]
  businesses: WaitingBusiness[]
  members: WaitingMember[]
}

// One line of a streamed answer: text pieces, then done, error, or a refusal.
export interface AnswerEvent {
  type?: string
  text?: string
  status?: string
  reason?: string
}
