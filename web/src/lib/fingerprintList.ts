// The admin page's two lists of fingerprints: the blocked list (D91) and the free-month list
// (D161). Ava gives only a count, and takes someone off by a typed Telegram id, phone, WhatsApp
// id or email. `useFingerprintList` is the state one card shows (FingerprintList.vue).
import { reactive } from 'vue'
import { getJson, postJson } from './api'
import { failureMessage } from './failure'

// What a removal did, each a text of the list's own (i18n adminPeople.ts). 'removed' and
// 'noMatch' are both lists'. The free-month list's others: the month runs `until` a day, or was
// `over` on it; `canSignUp`, as no account has the identifier; `paid`, whose days stay.
export interface RemovalResult {
  outcome: 'removed' | 'noMatch' | 'until' | 'over' | 'canSignUp' | 'paid'
  day: string | null // the free month's last day, for the two that name it
}

interface FingerprintListState {
  count: number | null // null until read
  busy: boolean
  result: RemovalResult | null // null before any removal
  problem: string
}

// As Ava answers a free-month removal (src/ava/api/people_models.py: FreeMonthGivenResponse).
interface FreeMonthGiven {
  removed: number
  account: 'none' | 'unchanged' | 'paid' | 'changed'
  free_month_ends_on: string | null // null: no account, plans not started, or a test user
  is_free_month_over: boolean // on the person's own day
}

export async function removeFromBlockedList(identifier: string): Promise<RemovalResult> {
  const { removed } = await postJson<{ removed: number }>('/api/admin/blocked-list/removals', { identifier })
  return { outcome: removed ? 'removed' : 'noMatch', day: null }
}

export async function giveFreeMonthAgain(identifier: string): Promise<RemovalResult> {
  const given = await postJson<FreeMonthGiven>('/api/admin/free-month-list/removals', { identifier })
  return { outcome: outcomeOf(given), day: given.free_month_ends_on }
}

function outcomeOf(given: FreeMonthGiven): RemovalResult['outcome'] {
  // An account's cut month can be given back with nothing left on the list, so that counts too.
  if (!given.removed && given.account !== 'changed') return 'noMatch'
  if (given.account === 'none') return 'canSignUp'
  if (given.account === 'paid') return 'paid'
  if (!given.free_month_ends_on) return 'removed'
  return given.is_free_month_over ? 'over' : 'until'
}

export function useFingerprintList(path: string, takeOff: (identifier: string) => Promise<RemovalResult>) {
  const state = reactive<FingerprintListState>({ count: null, busy: false, result: null, problem: '' })

  async function load(): Promise<void> {
    try {
      state.count = (await getJson<{ count: number }>(path)).count
    } catch (error) {
      state.problem = failureMessage(error)
    }
  }

  async function remove(identifier: string): Promise<void> {
    Object.assign(state, { busy: true, result: null, problem: '' })
    try {
      state.result = await takeOff(identifier)
      await load()
    } catch (error) {
      state.problem = failureMessage(error)
    } finally {
      state.busy = false
    }
  }

  return { state, load, remove }
}
