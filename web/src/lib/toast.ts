// A short confirmation that shows for a few seconds after an action (boards AsetAddSuccess,
// MoreAsetOn): what happened and, under it, a quieter line. Showing another replaces it.
import { onBeforeUnmount, ref } from 'vue'

const SHOWN_MS = 5000

export interface Toast {
  text: string
  note?: string
}

export function useToast() {
  const toast = ref<Toast | null>(null)
  let hideTimer: ReturnType<typeof setTimeout> | undefined

  function show(text: string, note?: string): void {
    clearTimeout(hideTimer)
    toast.value = { text, note }
    hideTimer = setTimeout(() => (toast.value = null), SHOWN_MS)
  }

  onBeforeUnmount(() => clearTimeout(hideTimer))
  return { toast, show }
}
