// A value that follows another once it has stopped changing for a moment. What's chosen in
// Catatan's column headers reaches the rows this way, so several ticks or a typed amount land
// as one change, with the searching badge in between (lib/searchBadge.ts).
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'

export const FILTER_PAUSE_MS = 500 // how long the headers' choices have to rest before they apply

export interface Settled<T> {
  settled: Ref<T>
  isWaiting: Ref<boolean>
}

export function useSettled<T>(source: Ref<T>, pauseMs: number = FILTER_PAUSE_MS): Settled<T> {
  const settled = ref(source.value) as Ref<T>
  const isWaiting = ref(false)
  let restTimer: ReturnType<typeof setTimeout> | undefined

  watch(source, (value) => {
    clearTimeout(restTimer)
    isWaiting.value = true
    restTimer = setTimeout(() => {
      settled.value = value
      isWaiting.value = false
    }, pauseMs)
  })
  onBeforeUnmount(() => clearTimeout(restTimer))

  return { settled, isWaiting }
}
