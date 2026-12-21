// The admin's people list (D91): the filter, which safety tools each row offers, and sending
// one. Block deletes the account after its grace unless the admin unblocks it; Delete data
// is for someone who asked, with Undo, except for a blocked person, whose way back is
// Unblock (so they get "delete sooner"). A deletion the person asked for themselves has
// no Undo: only they can take it back (bug 74). Ava refuses all of them on the admin's own
// account; the row offers none there either.
import { deleteJson, getJson, postJson } from './api'
import type { ApprovedPerson } from './types'

export type PeopleFilter = 'all' | 'active' | 'blocked' | 'deleting'
export const PEOPLE_FILTERS: PeopleFilter[] = ['all', 'active', 'blocked', 'deleting']

export type SafetyAction = 'block' | 'unblock' | 'delete' | 'sooner' | 'undo'
// The ones that delete: confirmed by typing the person's tag, not one tap.
export const TYPED_ACTIONS: SafetyAction[] = ['delete', 'sooner']

const ROUTES: Record<Exclude<SafetyAction, 'undo'>, string> = {
  block: 'block',
  unblock: 'unblock',
  delete: 'deletion',
  sooner: 'deletion',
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
  if (!person.delete_after) return ['block', 'delete']
  return isTheirOwnDeletion(person) ? ['block'] : ['undo', 'block']
}

export function isTheirOwnDeletion(person: ApprovedPerson): boolean {
  return person.deletion_requested_by === 'person'
}

export async function sendAction(userId: string, action: SafetyAction): Promise<void> {
  const path = `/api/admin/people/${userId}`
  if (action === 'undo') await deleteJson(`${path}/deletion`)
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
