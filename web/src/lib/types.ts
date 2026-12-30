// The shapes the web back end returns: Ava's answers, passed through unchanged.

import type { Currency } from './money'
import type { Lang } from './preferences'

export type ApprovalStatus = 'pending' | 'approved' | 'declined'

export interface Me {
  signed_in: boolean
  // "unregistered": a newcomer whose verified login waits for them to accept the agreement (D35).
  status?: ApprovalStatus | 'unregistered'
  needs_agreement?: boolean
  // The Telegram name and @username Ava last saw (D36); null for someone made another way.
  display_name?: string | null
  username?: string | null
  is_admin?: boolean
  home_currency?: Currency // what plain amounts are read in (D39)
  needs_setup?: boolean // approved, and the first setup not yet answered or skipped (D43)
  needs_username?: boolean // let in, not frozen, and no Yosan username yet (D144)
  yosan_username?: string | null // their own name in Yosan; null until chosen (D144)
  is_frozen?: boolean // paused at their request (D102): the banner shows, Add and Ask are off
  language?: Lang | null // the language chosen in that setup, on Telegram or here
  delete_after?: string | null // when an asked-for deletion takes effect (ISO); null when none
  csrf_token?: string
  has_telegram?: boolean // false for an email sign-up until it connects a chat (D73)
  has_only_whatsapp?: boolean // their one chat is WhatsApp (D118)
  bot_username: string | null
  bot_id: string | null
  turnstile_site_key?: string | null // public: Cloudflare's widget key (D74)
  email_signin?: boolean // the page offers email only once a sending domain exists (D82)
  web_signup?: boolean // and an email on no account may open one (D94)
  languages?: Lang[] // the languages the pickers offer, Ava's one list (D154)
  fallback_language?: Lang // what a page in a language not offered shows instead
  reports?: boolean // REPORTS_ON: the page offers "Laporkan / Usulkan" (D98)
  support_email?: string | null // whom to write to for help; null: not set, so nothing shows
  offer?: SignUpOffer | null // what Yosan costs, said before sign-up (D160); null: plans are off
  plans?: boolean // PLANS_START_ON has come: the menu offers Paket (D135)
}

// What a person joining today agrees to pay after the free month (D160), from Ava's catalogue.
export interface SignUpOffer {
  price_minor: number // a month
  currency: string
  extra_days: number // after the free month or a paid plan, before the freeze
  frozen_days: number // from the first frozen day to the deletion
}

// Someone on the admin's list (GET /api/admin/people), approved or blocked (D91): only the
// admin's own name comes back.
export interface ApprovedPerson {
  user_id: string
  who: string // the short tag from their id
  joined_at: string
  agreement_version: number | null
  has_telegram: boolean
  is_you: boolean
  display_name: string | null
  username: string | null
  status: 'approved' | 'blocked'
  delete_after: string | null // when their data goes, if a deletion is pending
  // Who asked for it (D91): only the person undoes their own request.
  deletion_requested_by: 'person' | 'admin' | 'block' | null
  frozen_at: string | null // when the admin froze it at their request (D102); null when not
  frozen_reason: string | null // the admin's own words; null when not frozen
  is_test_user: boolean // never pays, so never frozen or deleted for it (D160)
  // The first day frozen for not paying and the day the account is deleted, as ISO dates; they
  // may still be ahead. Null for a test user, while plans are off, or while nothing ends.
  unpaid_frozen_on: string | null
  unpaid_deleted_on: string | null
}

// A receipt kept with an entry (D32): what it is, never what it says.
export interface Receipt {
  attachment_id: string
  entry_id: string
  media_type: string // image/webp or application/pdf
  size_bytes: number
  created_at: string
}

export interface Entry {
  entry_id: string
  transaction_name: string
  amount_minor: number // whole rupiah or yen; cents only for currencies that have them (D39)
  currency: string
  occurred_on: string
  occurred_time?: string | null // "19:30" on the person's clock; null on older entries
  direction: 'spending' | 'income'
  category: string | null
  saved_at?: string | null // ISO with offset; null for entries from before it was kept
  edited_at?: string | null // set once the entry is changed
  receipts?: Receipt[] // in the list; a just-saved entry has none yet
}

// What the edit drawer and the category menu may change; anything left out stays.
export interface EntryChanges {
  transaction_name?: string
  amount_minor?: number // whole rupiah or yen, as Entry's (D39)
  occurred_on?: string
  occurred_time?: string
  direction?: Entry['direction']
  category?: string
  remember_category?: boolean // "Ingat untuk …" (D31)
}

// A draft changed before it's saved: it comes back to be confirmed (draft_changes.py).
export interface DraftChanges {
  transaction_name?: string
  amount_minor?: number // whole rupiah or yen, as Entry's (D39)
  category?: string
  occurred_on?: string
  occurred_time?: string
  direction?: Entry['direction'] // flipped on the card; Yosan picks a category of that side
}

export interface EntryList {
  entries: Entry[]
  // Minor units per direction, then per currency: { spending: { IDR: 350000 } }.
  totals_minor_units: Record<string, Record<string, number>>
  is_truncated: boolean
}

// needs_name and name_cancelled: a bare amount waiting for its name, and that wait ended (D112)
export type DraftStatus =
  | 'draft'
  | 'choose_amount'
  | 'not_an_entry'
  | 'sensitive_number'
  | 'unreadable'
  | 'refused'
  | 'needs_name'
  | 'name_cancelled'

export interface Draft {
  status: DraftStatus
  draft_id?: string
  transaction_name?: string
  amount_minor?: number | null // whole rupiah or yen (D39); null while the amount is ambiguous
  amount_choices?: number[] | null
  currency?: string
  direction?: string
  category?: string | null
  // What the category may be changed to; the bot offers the same list (D31).
  category_choices?: string[]
  occurred_on?: string
  occurred_time?: string | null
  is_changed?: boolean // changed since Yosan read it: the card says so before Save
  reason?: string
  why?: string
  request_id?: string // links the draft to its exchange in the Ask thread (D37)
  confirm_currency?: boolean // "25rb" from someone whose home is yen: read as rupiah (D39)
  kind_line?: string | null // D156: shown above the draft or note when its words call for one
}

export interface SavedEntry extends Entry {
  status: string
}

// Money summed over a range (GET /api/entries/totals): per period, and per category.
export interface PeriodTotal {
  period: string // "2026-12-08", "2026-12" or "2026", as the grain writes it
  direction: string
  currency: string
  total_minor: number
}

export interface CategoryTotal {
  category: string // Yosan totals entries with no category under Lainnya
  direction: string
  currency: string
  total_minor: number
}

export interface RangeTotals {
  grain: string
  periods: PeriodTotal[]
  categories: CategoryTotal[]
  first_day: string | null // the oldest entry's day, where "all time" starts
}

// A span's highlights (GET /api/entries/highlights), per direction and currency.
export interface EntryCount {
  direction: string
  currency: string
  uncategorised: number
}

export interface WeekdayTotal {
  weekday: number // 1 is Monday, 7 is Sunday
  direction: string
  currency: string
  total_minor: number
}

export interface RangeHighlights {
  counts: EntryCount[]
  biggest: Entry[] // the five biggest per direction and currency, biggest first
  weekdays: WeekdayTotal[]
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
  invites_open: boolean // false in a business made since plans started (D131)
}

export interface WaitingBusiness {
  business_id: string
  name: string
  requested_at: string
}

// Since open sign-up (D78, D79) Ava sends only the new businesses: people are let in at
// once, and joiners wait for their business's owner.
export interface Approvals {
  businesses: WaitingBusiness[]
}

// One line of a streamed answer: text pieces, then done, error, or a refusal.
export interface AnswerEvent {
  type?: string
  text?: string
  status?: string
  reason?: string
  back_on?: string // on a plan's refusal (D129): the day the questions come back, YYYY-MM-DD
  request_id?: string // on the final event
  entry_count?: number // on the final event: how many entries the answer's totals cover
  answer?: string // on the final event: the whole answer
  is_kind_text?: boolean // on the final event: the answer is the kind text, shown once and unrated (bug 251)
}
