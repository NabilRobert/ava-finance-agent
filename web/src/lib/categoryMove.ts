// Moving a saved entry to another category, from the ledger's menu or the phone's sheet.
// "Ingat untuk …" is on by default, as in the design: Ava files the entry's words under
// the new category for next time (D31).
import { ref, type Ref } from 'vue'
import { changeEntry } from './entries'
import { failureMessage } from './failure'
import type { Entry } from './types'

export interface CategoryMove {
  remember: Ref<boolean>
  isSaving: Ref<boolean>
  problem: Ref<string>
  moveTo: (category: string) => Promise<Entry | null>
}

export function useCategoryMove(entry: () => Entry, businessId: () => string | null): CategoryMove {
  const remember = ref(true)
  const isSaving = ref(false)
  const problem = ref('')

  async function moveTo(category: string): Promise<Entry | null> {
    isSaving.value = true
    problem.value = ''
    try {
      const changes = { category, remember_category: remember.value }
      return await changeEntry(entry().entry_id, changes, businessId())
    } catch (error) {
      problem.value = failureMessage(error)
      return null
    } finally {
      isSaving.value = false
    }
  }

  return { remember, isSaving, problem, moveTo }
}
