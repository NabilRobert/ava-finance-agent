// The admin's approvals (D23), for the Admin page: what's waiting, by kind, as rows for
// ApprovalList; the people already approved; and deciding, one at a time or all of a kind.
// A decision Ava couldn't take is kept (failed) so its row can say why and offer a retry;
// an approved person is remembered (newId) so they drop into the approved list, and each
// approval bumps celebrateKey for the count's burst.
import { computed, ref, type Ref } from 'vue'
import type { FailedDecision, Waiting } from '@/components/admin/ApprovalList.vue'
import { getJson, postJson } from './api'
import { timeAgo } from './dates'
import { failureMessage } from './failure'
import { i18n } from '@/i18n'
import type { Lang } from './preferences'
import type { ApprovedPerson, Approvals } from './types'

export type ApprovalKind = 'people' | 'businesses' | 'members'
export const APPROVAL_KINDS: ApprovalKind[] = ['people', 'businesses', 'members']
const USER_PATH = 'users/' // an approval path for a person: users/<user id>

export interface ApprovedList {
  people: ApprovedPerson[]
  required_version: number // the agreement version a person must have accepted (D49)
  grace_days: number // Delete data's grace (D91)
  block_grace_days: number // a Block's, before its deletion
}

// Everyone the admin let in or blocked (/api/admin/people): Admin's list, and the people the
// Logs page can pick (D101).
export function loadApprovedPeople(): Promise<ApprovedList> {
  return getJson<ApprovedList>('/api/admin/people')
}

// "10 min ago", "yesterday" or the date, in the interface language: shared with the reports inbox.
export function when(requestedAt: string): string {
  const { t, locale } = i18n.global
  const ago = timeAgo(locale.value as Lang, requestedAt)
  return ago.unit === 'date' ? ago.date : t(`admin.ago.${ago.unit}`, { n: ago.n })
}

function rowsOf(waiting: Approvals | null): Record<ApprovalKind, Waiting[]> {
  const { t } = i18n.global
  return {
    people: (waiting?.users ?? []).map((user) => ({
      key: user.user_id,
      label: user.display_name,
      detail: [user.username ? `@${user.username}` : '', t('admin.signedUp', { when: when(user.requested_at) })]
        .filter(Boolean)
        .join(' · '),
      path: `${USER_PATH}${user.user_id}`,
    })),
    businesses: (waiting?.businesses ?? []).map((business) => ({
      key: business.business_id,
      label: business.name,
      detail: when(business.requested_at),
      path: `businesses/${business.business_id}`,
    })),
    members: (waiting?.members ?? []).map((member) => ({
      key: `${member.business_id}/${member.user_id}`,
      label: member.display_name,
      detail: `→ ${member.business_name} · ${when(member.requested_at)}`,
      path: `members/${member.business_id}/${member.user_id}`,
    })),
  }
}

interface Outcome {
  failed: Ref<FailedDecision | null>
  newId: Ref<string>
  celebrateKey: Ref<number>
}

// Sends one decision; true when Ava took it, else the row keeps why. An approval bumps the
// burst and, for a person, remembers who to mark in the approved list.
async function sendDecision(outcome: Outcome, path: string, approve: boolean): Promise<boolean> {
  try {
    await postJson(`/api/admin/approvals/${path}`, { approve })
    outcome.failed.value = null
    if (!approve) return true
    outcome.celebrateKey.value += 1
    if (path.startsWith(USER_PATH)) outcome.newId.value = path.slice(USER_PATH.length)
    return true
  } catch (error) {
    outcome.failed.value = { path, approve, message: failureMessage(error) }
    return false
  }
}

export function useApprovals(onDecided: () => void) {
  const waiting = ref<Approvals | null>(null)
  const approved = ref<ApprovedList | null>(null)
  const busyPath = ref('') // a decision on its way: an item's path, or 'all'
  const outcome: Outcome = { failed: ref(null), newId: ref(''), celebrateKey: ref(0) }
  const lists = computed(() => rowsOf(waiting.value))
  const pendingCount = computed(() =>
    waiting.value ? APPROVAL_KINDS.reduce((sum, kind) => sum + lists.value[kind].length, 0) : null,
  )

  async function load(): Promise<void> {
    const [queue, people] = await Promise.all([getJson<Approvals>('/api/admin/approvals'), loadApprovedPeople()])
    waiting.value = queue
    approved.value = people
  }

  // Each path in turn, stopping at the first refusal; then the lists show what's left.
  async function decideEach(paths: string[], approve: boolean, busy: string): Promise<void> {
    busyPath.value = busy
    try {
      for (const path of paths) if (!(await sendDecision(outcome, path, approve))) break
      await load()
      onDecided()
    } finally {
      busyPath.value = ''
    }
  }

  const decide = (path: string, approve: boolean): Promise<void> => decideEach([path], approve, path)
  const approveAll = (items: Waiting[]): Promise<void> =>
    decideEach(
      items.map((item) => item.path),
      true,
      'all',
    )

  return { waiting, approved, lists, pendingCount, busyPath, ...outcome, load, decide, approveAll }
}
