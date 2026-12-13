// What Catatan's searching badge shows (SearchingBadge): a circling magnifier while the
// search waits for typing to pause, then for a moment the answer: a check when entries
// matched, an X when none did. Clearing the search shows no answer. When a check goes, the
// rows are revealing for a moment: they slide in from the left (motion.css: .search-reveal).
import { computed, onBeforeUnmount, ref, watch, type ComputedRef, type Ref } from 'vue'

export type SearchBadgeState = 'searching' | 'found' | 'none'
type Outcome = Exclude<SearchBadgeState, 'searching'>

export const OUTCOME_SHOWN_MS = 1200 // how long the check or the X stays before it goes
export const REVEAL_MS = 700 // the rows' staggered slide-in: 12 rows' delay plus one slide

export interface SearchBadge {
  badge: ComputedRef<SearchBadgeState | null>
  isRevealing: Ref<boolean>
}

export function useSearchBadge(search: Ref<string>, isWaiting: Ref<boolean>, matchCount: () => number): SearchBadge {
  const outcome = ref<Outcome | null>(null)
  const isRevealing = ref(false)
  let hideTimer: ReturnType<typeof setTimeout> | undefined
  let revealTimer: ReturnType<typeof setTimeout> | undefined

  function reveal(): void {
    isRevealing.value = true
    revealTimer = setTimeout(() => (isRevealing.value = false), REVEAL_MS)
  }

  function hide(): void {
    clearTimeout(hideTimer)
    clearTimeout(revealTimer)
    isRevealing.value = false
    outcome.value = null
  }

  function answerThenReveal(): void {
    const wasFound = outcome.value === 'found'
    hide()
    if (wasFound) reveal()
  }

  watch(isWaiting, (waiting) => {
    if (waiting) hide()
  })
  watch(search, (text) => {
    hide()
    if (!text.trim()) return
    outcome.value = matchCount() > 0 ? 'found' : 'none'
    hideTimer = setTimeout(answerThenReveal, OUTCOME_SHOWN_MS)
  })
  onBeforeUnmount(hide)

  const badge = computed(() => (isWaiting.value ? 'searching' : outcome.value))
  return { badge, isRevealing }
}
