// The admin's approvals for the Admin page: the businesses waiting (D79: people are let in
// at once since D78, and joiners wait for their business's owner), as rows for ApprovalList;
// the people already let in; and deciding, one at a time or all. A decision Ava couldn't take
// is kept (failed) so its row can say why and offer a retry, and each approval bumps
// celebrateKey for the count's burst.
import { computed, ref, type Ref } from 'vue'
import type { FailedDecision, Waiting } from '@/components/admin/ApprovalList.vue'
import { getJson, postJson } from './api'
import { timeAgo } from './dates'
import { failureMessage } from './failure'
import { i18n } from '@/i18n'
import type { Lang } from './preferences'
import type { ApprovedPerson, Approvals } from './types'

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

function rowsOf(waiting: Approvals | null): Waiting[] {
  return (waiting?.businesses ?? []).map((business) => ({
    key: business.business_id,
    label: business.name,
    detail: when(business.requested_at),
    path: `businesses/${business.business_id}`,
  }))
}

interface Outcome {
  failed: Ref<FailedDecision | null>
  celebrateKey: Ref<number>
}

// Sends one decision; true when Ava took it, else the row keeps why. An approval bumps the
// burst.
async function sendDecision(outcome: Outcome, path: string, approve: boolean): Promise<boolean> {
  try {
    await postJson(`/api/admin/approvals/${path}`, { approve })
    outcome.failed.value = null
    if (approve) outcome.celebrateKey.value += 1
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
  const outcome: Outcome = { failed: ref(null), celebrateKey: ref(0) }
  const rows = computed(() => rowsOf(waiting.value))
  const pendingCount = computed(() => (waiting.value ? rows.value.length : null))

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

  return { waiting, approved, rows, pendingCount, busyPath, ...outcome, load, decide, approveAll }
}
