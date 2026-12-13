// What Catatan's searching badge shows (SearchingBadge): a circling magnifier while a typed
// search waits, pulsing dots while the column filters do, then for a moment the answer: a
// check when entries matched, an X when none did. Clearing them all shows no answer.
import { computed, onBeforeUnmount, ref, watch, type ComputedRef } from 'vue'

export type Waiting = 'searching' | 'filtering'
export type SearchBadgeState = Waiting | 'found' | 'none'
type Outcome = Exclude<SearchBadgeState, Waiting>

export const OUTCOME_SHOWN_MS = 1200 // how long the check or the X stays before it goes

// query: what the rows are narrowed by (it changes when the search or filters apply);
// hasQuery: whether anything narrows or orders them at all; waitingFor: what's about to apply.
export function useSearchBadge(
  query: () => unknown,
  hasQuery: () => boolean,
  waitingFor: () => Waiting | null,
  matchCount: () => number,
): ComputedRef<SearchBadgeState | null> {
  const outcome = ref<Outcome | null>(null)
  let hideTimer: ReturnType<typeof setTimeout> | undefined

  function hide(): void {
    clearTimeout(hideTimer)
    outcome.value = null
  }

  watch(waitingFor, (waiting) => {
    if (waiting) hide()
  })
  watch(query, () => {
    hide()
    if (!hasQuery()) return
    outcome.value = matchCount() > 0 ? 'found' : 'none'
    hideTimer = setTimeout(hide, OUTCOME_SHOWN_MS)
  })
  onBeforeUnmount(hide)

  return computed(() => waitingFor() ?? outcome.value)
}
