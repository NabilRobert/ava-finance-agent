// A phone page's title beside its buttons, or on a row of its own (D142). A page under More
// carries a back button, the bell and the flag, which leave a long title ("Pembayaran",
// "Pengumuman") only a few letters. So when the whole title doesn't fit beside them, the
// buttons keep row one and the title takes row two at full width; a short one ("Akun")
// stays beside them. Put ref="titleRow" on the header and ref="pageTitle" on the heading.
import { onBeforeUnmount, onMounted, ref, useTemplateRef, watch, type WatchSource } from 'vue'
import { usePhoneScreen } from './screen'

// What one row would hold: the row's inner width, the other things' widths and the gap
// between items, and the title's whole width on one line.
export interface RowRoom {
  rowWidth: number
  otherWidths: readonly number[]
  gap: number
  titleWidth: number
}

export function isTitleOnItsOwnRow(room: RowRoom): boolean {
  const othersWidth = room.otherWidths.reduce((sum, width) => sum + width, 0)
  const besideRoom = room.rowWidth - othersWidth - room.gap * room.otherWidths.length
  return room.titleWidth > besideRoom
}

function measuredRoom(row: HTMLElement, title: HTMLElement): RowRoom {
  const style = getComputedStyle(row)
  const padding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight)
  const titleBox = title.closest<HTMLElement>('[data-title-box]') ?? title
  const others = [...row.children].filter(
    (child): child is HTMLElement => child instanceof HTMLElement && child !== titleBox,
  )
  const shown = others.filter((child) => child.offsetWidth > 0) // hidden ones take no room
  return {
    rowWidth: row.clientWidth - padding,
    otherWidths: shown.map((child) => child.offsetWidth),
    gap: parseFloat(style.columnGap) || 0,
    titleWidth: textWidth(title),
  }
}

// The text's own width, even while it is cut short. Not the heading's scrollWidth: on a row
// of its own the heading is as wide as the row, so a short title would read as long and
// never move back. A title wrapped on its own row measures about the row's width, still
// more than the room beside the buttons, so it stays there.
function textWidth(title: HTMLElement): number {
  const text = document.createRange()
  text.selectNodeContents(title)
  return text.getBoundingClientRect().width
}

// `title` changes when the page or the language does, so the row is measured again then.
export function useTitleRow(title: WatchSource<string>) {
  const row = useTemplateRef<HTMLElement>('titleRow')
  const heading = useTemplateRef<HTMLElement>('pageTitle')
  const isPhone = usePhoneScreen()
  const isOwnRow = ref(false)
  let watcher: ResizeObserver | null = null

  function measure(): void {
    if (!isPhone.value || !row.value || !heading.value) {
      isOwnRow.value = false
      return
    }
    isOwnRow.value = isTitleOnItsOwnRow(measuredRoom(row.value, heading.value))
  }

  watch([title, isPhone], () => requestAnimationFrame(measure), { flush: 'post' })
  onMounted(() => {
    measure()
    void document.fonts?.ready.then(measure) // a theme's font changes the title's width
    // jsdom (the tests) has no ResizeObserver; the first measure is enough there.
    if (!row.value || typeof ResizeObserver === 'undefined') return
    watcher = new ResizeObserver(measure)
    watcher.observe(row.value)
  })
  onBeforeUnmount(() => watcher?.disconnect())

  return { isOwnRow }
}
