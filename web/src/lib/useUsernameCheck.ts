// Checks a username as it's typed (D144), shared by the username screen, Akun and Paket:
// after a pause in typing, and only the answer for what the box holds now is kept, so a
// slow answer for "cit" never overwrites the one for "citra". Too many checks says so; a
// failed check (Ava away) shows nothing, as the save checks again anyway.
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import { CHECK_PAUSE_MS, checkUsername, type CheckedName } from './usernames'

export function useUsernameCheck(name: Ref<string>): {
  checked: Ref<CheckedName | null>
  isChecking: Ref<boolean>
} {
  const checked = ref<CheckedName | null>(null)
  const isChecking = ref(false)
  let pause: ReturnType<typeof setTimeout> | undefined
  let latest = 0

  async function check(typed: string, asked: number): Promise<void> {
    try {
      const answer = await checkUsername(typed)
      if (asked === latest) checked.value = answer
    } catch {
      if (asked === latest) checked.value = null
    } finally {
      if (asked === latest) isChecking.value = false
    }
  }

  watch(
    name,
    (typed) => {
      clearTimeout(pause)
      latest += 1
      checked.value = null
      isChecking.value = typed.trim() !== ''
      if (!isChecking.value) return
      const asked = latest
      pause = setTimeout(() => void check(typed, asked), CHECK_PAUSE_MS)
    },
    { immediate: true },
  )
  onBeforeUnmount(() => clearTimeout(pause))
  return { checked, isChecking }
}
