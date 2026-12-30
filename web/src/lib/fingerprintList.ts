// The admin page's two lists of fingerprints: the blocked list (D91) and the free-month list
// (D161). Ava gives only a count, and takes someone off by a typed Telegram id, phone, WhatsApp
// id or email. `useFingerprintList` is the state one card shows (FingerprintList.vue).
import { reactive } from 'vue'
import { getJson, postJson } from './api'
import { failureMessage } from './failure'

// What a removal did: 'paid' is someone off the free-month list whose paid days stay as they are.
export type RemovalResult = 'removed' | 'paid' | 'noMatch'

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
}

export async function removeFromBlockedList(identifier: string): Promise<RemovalResult> {
  const { removed } = await postJson<{ removed: number }>('/api/admin/blocked-list/removals', { identifier })
  return removed ? 'removed' : 'noMatch'
}

// An account's cut month can be given back with nothing left on the list, so that counts too.
export async function giveFreeMonthAgain(identifier: string): Promise<RemovalResult> {
  const given = await postJson<FreeMonthGiven>('/api/admin/free-month-list/removals', { identifier })
  if (given.account === 'changed') return 'removed'
  if (!given.removed) return 'noMatch'
  return given.account === 'paid' ? 'paid' : 'removed'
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
