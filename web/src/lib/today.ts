// Today's date on this device, kept current while a page stays open. A page that read the
// date once at setup kept yesterday after midnight: it couldn't pick the new day, and its
// "so far this month" stopped a day short. A minute's check, not one timer for midnight,
// because a sleeping laptop fires a long timer late or not at all.
import { onBeforeUnmount, readonly, ref, type Ref } from 'vue'
import { localIsoDate } from './month'

export const TODAY_CHECK_MS = 60_000

export function useToday(): Readonly<Ref<string>> {
  const today = ref(localIsoDate())
  const checker = setInterval(() => {
    const now = localIsoDate()
    if (now !== today.value) today.value = now
  }, TODAY_CHECK_MS)
  onBeforeUnmount(() => clearInterval(checker))
  return readonly(today)
}
