// What Catatan's searching badge shows (SearchingBadge): a circling magnifier while the
// search waits for typing to pause, then for a moment the answer: a check when entries
// matched, an X when none did. Clearing the search shows no answer.
import { computed, onBeforeUnmount, ref, watch, type ComputedRef, type Ref } from 'vue'

export type SearchBadgeState = 'searching' | 'found' | 'none'
type Outcome = Exclude<SearchBadgeState, 'searching'>

export const OUTCOME_SHOWN_MS = 1200 // how long the check or the X stays before it goes

export function useSearchBadge(
  search: Ref<string>,
  isWaiting: Ref<boolean>,
  matchCount: () => number,
): ComputedRef<SearchBadgeState | null> {
  const outcome = ref<Outcome | null>(null)
  let hideTimer: ReturnType<typeof setTimeout> | undefined

  function hide(): void {
    clearTimeout(hideTimer)
    outcome.value = null
  }

  watch(isWaiting, (waiting) => {
    if (waiting) hide()
  })
  watch(search, (text) => {
    hide()
    if (!text.trim()) return
    outcome.value = matchCount() > 0 ? 'found' : 'none'
    hideTimer = setTimeout(hide, OUTCOME_SHOWN_MS)
  })
  onBeforeUnmount(hide)

  return computed(() => (isWaiting.value ? 'searching' : outcome.value))
}
