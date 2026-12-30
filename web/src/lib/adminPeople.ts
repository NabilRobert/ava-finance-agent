// The admin's people list (D91): the filter, which safety tools each row offers, and sending
// one. Block deletes the account after its grace unless the admin unblocks it; Delete data
// is for someone who asked, with Undo, except for a blocked person, whose way back is
// Unblock (so they get "delete sooner"). A deletion the person asked for themselves has
// no Undo: only they can take it back (bug 74). Ava refuses all of them on the admin's own
// account; the row offers none there either. Freeze (D102) pauses using an approved person's
// data at their request, with the admin's reason; Unfreeze ends it. Block clears a Freeze.
import { deleteJson, getJson, postJson } from './api'
import { localIsoDate } from './month'
import type { UnpaidDays } from './ownPlan'
import type { ApprovedPerson } from './types'

export type PeopleFilter = 'all' | 'active' | 'blocked' | 'deleting'
export const PEOPLE_FILTERS: PeopleFilter[] = ['all', 'active', 'blocked', 'deleting']

export type SafetyAction = 'block' | 'unblock' | 'delete' | 'sooner' | 'undo' | 'freeze' | 'unfreeze'
// The ones that delete: confirmed by typing the person's tag, not one tap.
export const TYPED_ACTIONS: SafetyAction[] = ['delete', 'sooner']
// The ones that take back what was done, shown in ink rather than the danger colour.
export const RESTORING_ACTIONS: SafetyAction[] = ['unblock', 'undo', 'unfreeze']
// Freeze asks for the admin's reason, never shown to the person; Ava checks the cap again.
export const REASONED_ACTIONS: SafetyAction[] = ['freeze']
export const MAX_FREEZE_REASON = 200

const ROUTES: Record<Exclude<SafetyAction, 'undo'>, string> = {
  block: 'block',
  unblock: 'unblock',
  delete: 'deletion',
  sooner: 'deletion',
  freeze: 'freeze',
  unfreeze: 'unfreeze',
}

export function isShown(person: ApprovedPerson, filter: PeopleFilter): boolean {
  if (filter === 'blocked') return person.status === 'blocked'
  if (filter === 'deleting') return person.delete_after !== null
  if (filter === 'active') return person.status === 'approved' && person.delete_after === null
  return true
}

export function actionsFor(person: ApprovedPerson): SafetyAction[] {
  if (person.is_you) return []
  if (person.status === 'blocked') return ['unblock', 'sooner']
  const freezing: SafetyAction = person.frozen_at ? 'unfreeze' : 'freeze'
  if (!person.delete_after) return [freezing, 'block', 'delete']
  return isTheirOwnDeletion(person) ? [freezing, 'block'] : ['undo', freezing, 'block']
}

export function isTheirOwnDeletion(person: ApprovedPerson): boolean {
  return person.deletion_requested_by === 'person'
}

// Frozen for not paying (D160): since when, and the day the account is deleted, if
// one is set. Null before the first frozen day, as Ava sends the days ahead of time.
export function unpaidFreeze(person: ApprovedPerson): UnpaidDays | null {
  const { unpaid_frozen_on: frozenOn, unpaid_deleted_on: deletedOn } = person
  if (!frozenOn || frozenOn > localIsoDate()) return null
  return { frozenOn, deletedOn }
}

// Someone who accepted no agreement, or one older than the version Ava requires, still owes
// it. A later version that needs no fresh acceptance (D49) isn't owed.
export function owesAgreement(person: ApprovedPerson, requiredVersion: number): boolean {
  return person.agreement_version === null || person.agreement_version < requiredVersion
}

// reason: the admin's words, for Freeze only.
export async function sendAction(userId: string, action: SafetyAction, reason?: string): Promise<void> {
  const path = `/api/admin/people/${userId}`
  if (action === 'undo') await deleteJson(`${path}/deletion`)
  else if (action === 'freeze') await postJson(`${path}/freeze`, { reason })
  else await postJson(`${path}/${ROUTES[action]}`)
}

// The blocked list (D91): a count, and removing the entry a typed Telegram id, phone or
// WhatsApp id matches. Its entries are fingerprints, so nothing else can be shown.
export async function loadBlockedCount(): Promise<number> {
  return (await getJson<{ count: number }>('/api/admin/blocked-list')).count
}

export async function removeFromBlockedList(identifier: string): Promise<number> {
  return (await postJson<{ removed: number }>('/api/admin/blocked-list/removals', { identifier })).removed
}
