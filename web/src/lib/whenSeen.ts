// Calls `onSeen` when an element scrolls near the view: the Logs page's foot, which loads the
// next, older page (D101). It looks again whenever the element is swapped. Without
// IntersectionObserver (an old browser, the tests) nothing is watched, and the page's own
// button loads the next page instead.
import { watch, type Ref } from 'vue'

const NEAR_PX = 400 // start loading a little before the foot shows, so scrolling rarely waits

export function whenSeen(target: Readonly<Ref<HTMLElement | null>>, onSeen: () => void): void {
  watch(
    target,
    (element, _previous, onCleanup) => {
      if (!element || typeof IntersectionObserver === 'undefined') return
      const observer = new IntersectionObserver(
        (seen) => {
          if (seen.some((entry) => entry.isIntersecting)) onSeen()
        },
        { rootMargin: `${NEAR_PX}px` },
      )
      observer.observe(element)
      onCleanup(() => observer.disconnect())
    },
    { flush: 'post' },
  )
}
