// Checks a username as it's typed (D144), shared by the username screen, Akun and Paket:
// after a pause in typing, and only the answer for what the box holds now is kept, so a
// slow answer for "cit" never overwrites the one for "citra". Too many checks says so; a
// failed check (Ava away) shows nothing, as the save checks again anyway.
// A save that didn't set the name (`showRefusal`) wins over an older check until the box
// changes, as a name can be taken between the check and the save.
import { computed, onBeforeUnmount, ref, watch, type ComputedRef, type Ref } from 'vue'
import { CHECK_PAUSE_MS, checkUsername, refusalOf, type CheckedName, type SavedName } from './usernames'

export interface UsernameCheck {
  checked: ComputedRef<CheckedName | null> // what the field shows: the save's refusal, else the check
  isChecking: Ref<boolean>
  showRefusal: (saved: SavedName) => boolean // true when the save didn't set a name
}

export function useUsernameCheck(name: Ref<string>): UsernameCheck {
  const answer = ref<CheckedName | null>(null)
  const refused = ref<CheckedName | null>(null)
  const isChecking = ref(false)
  let pause: ReturnType<typeof setTimeout> | undefined
  let latest = 0

  async function check(typed: string, asked: number): Promise<void> {
    try {
      const checked = await checkUsername(typed)
      if (asked === latest) answer.value = checked
    } catch {
      if (asked === latest) answer.value = null
    } finally {
      if (asked === latest) isChecking.value = false
    }
  }

  watch(
    name,
    (typed) => {
      clearTimeout(pause)
      latest += 1
      answer.value = null
      refused.value = null
      isChecking.value = typed.trim() !== ''
      if (!isChecking.value) return
      const asked = latest
      pause = setTimeout(() => void check(typed, asked), CHECK_PAUSE_MS)
    },
    { immediate: true },
  )
  onBeforeUnmount(() => clearTimeout(pause))

  function showRefusal(saved: SavedName): boolean {
    refused.value = refusalOf(saved)
    return refused.value !== null
  }

  return { checked: computed(() => refused.value ?? answer.value), isChecking, showRefusal }
}
