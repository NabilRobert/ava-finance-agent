// Deleting everything Yosan keeps about the person (boards DeleteMyData, AccountDeletion,
// AccountDeletionCancelled): asking starts a 3-day grace period, which can be undone.
// Whether one is pending comes with /api/me (session.me.delete_after), so Account shows the
// undo after a reload too. Shared by the pending card and the privacy card.
import { computed, ref } from 'vue'
import { deleteJson, postJson } from './api'
import { addDays } from './dateRange'
import { failureMessage } from './failure'
import { localIsoDate, numericDate } from './month'
import { loadBusinesses, session } from './session'

export const GRACE_DAYS = 3 // the server's grace period (src/ava/deletion.py: GRACE_PERIOD)

const isBusy = ref(false)
const problem = ref('')
const isJustUndone = ref(false) // for "Dibatalkan: datamu tetap ada."

export function useDeletion() {
  const deleteAfter = computed(() => session.me?.delete_after ?? null)
  // "12/12/26": the pending deadline on this device's clock, or, before asking, when it would be.
  const deadlineText = computed(() =>
    numericDate(deleteAfter.value ? localIsoDate(new Date(deleteAfter.value)) : addDays(localIsoDate(), GRACE_DAYS)),
  )

  async function run(work: () => Promise<void>): Promise<boolean> {
    isBusy.value = true
    problem.value = ''
    try {
      await work()
      return true
    } catch (error) {
      problem.value = failureMessage(error)
      return false
    } finally {
      isBusy.value = false
    }
  }

  function schedule(): Promise<boolean> {
    return run(async () => {
      const answer = await postJson<{ delete_after: string }>('/api/deletion')
      if (session.me) session.me.delete_after = answer.delete_after
      isJustUndone.value = false
    })
  }

  function undo(): Promise<boolean> {
    return run(async () => {
      await deleteJson('/api/deletion')
      if (session.me) session.me.delete_after = null
      isJustUndone.value = true
      await loadBusinesses() // skipped while the deletion was pending: Yosan refused them
    })
  }

  return { deleteAfter, deadlineText, isBusy, problem, isJustUndone, schedule, undo }
}
