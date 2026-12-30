// A made-up person on the admin's list, as lib/types.ts types them: let in, nothing pending,
// nothing owed. Each test names only what it changes.
import type { ApprovedPerson } from '@/lib/types'

export function personWith(changes: Partial<ApprovedPerson> = {}): ApprovedPerson {
  return {
    user_id: 'p1',
    who: 'p1p1p1',
    joined_at: '2026-12-01T09:00:00Z',
    agreement_version: 8,
    has_telegram: true,
    is_you: false,
    display_name: null,
    username: null,
    status: 'approved',
    delete_after: null,
    deletion_requested_by: null,
    frozen_at: null,
    frozen_reason: null,
    is_test_user: false,
    unpaid_frozen_on: null,
    unpaid_deleted_on: null,
    ...changes,
  }
}
