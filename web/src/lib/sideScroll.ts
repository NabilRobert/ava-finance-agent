// A table too wide for a phone scrolls sideways inside its card, with a fade on the right
// while there is more to see (Catatan's phone ledger, Ask's answer tables). Put
// ref="scroller" on the scrolling box and call `measure` on its scroll; the box is also
// watched for size changes, so the fade is right when rows stream in or the screen turns.
import { onBeforeUnmount, onMounted, ref, useTemplateRef } from 'vue'

const EDGE_SLACK_PX = 2 // a scroll this close to the end counts as at the end

export function useSideScroll() {
  const scroller = useTemplateRef<HTMLElement>('scroller')
  const hasMoreRight = ref(false)
  let watcher: ResizeObserver | null = null

  function measure(): void {
    const box = scroller.value
    if (!box) return
    hasMoreRight.value = box.scrollLeft + box.clientWidth < box.scrollWidth - EDGE_SLACK_PX
  }

  onMounted(() => {
    measure()
    const box = scroller.value
    // jsdom (the tests) has no ResizeObserver; the first measure is enough there.
    if (!box || typeof ResizeObserver === 'undefined') return
    watcher = new ResizeObserver(measure)
    watcher.observe(box)
    if (box.firstElementChild) watcher.observe(box.firstElementChild)
  })
  onBeforeUnmount(() => watcher?.disconnect())

  return { hasMoreRight, measure }
}
