// A draft as the draft-card and Add tests use it, and the beat a saved card waits.
import type { Draft } from '@/lib/types'

export const DRAFT: Draft = {
  status: 'draft',
  draft_id: 'd1',
  transaction_name: 'kopi',
  amount_minor: 35000,
  currency: 'IDR',
  direction: 'spending',
  category: 'Makan',
  occurred_on: '2026-12-04',
}

// Save shows its stamp before the card moves on, so a saved draft is reported a beat later.
export const afterTheStamp = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 300))
