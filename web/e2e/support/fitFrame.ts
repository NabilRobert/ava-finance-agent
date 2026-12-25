// In the page, for the phone fit journey: one frame's measures, recorded on every animation
// frame while a page opens, and the page's foot against the bottom bar once it has settled
// (support/fitPage.ts says how these scripts share their tools).
import type { BarFrame, FitSettings, Frame } from './fitPage'

export interface FootBlock {
  overlap: number // px main's last block reaches under the bar, the page scrolled to its end
  text: string
}

export interface LowestTap {
  overlap: number // px its foot reaches under the bar: 0 or less is clear of it
  isOnTop: boolean // nothing covers its centre, so a tap lands on it (what force: true skips)
  text: string
}

/** `__fitBar`: `readBar` measures the bottom bar, and `overlapWithBar` says how far a box's
 * foot reaches below the bar's top where the bar covers it (0 or less: clear). The raised
 * Ask button rises about 18px above the bar's own edge, but only in the middle column, so
 * each part counts only over the boxes it spans. */
export function installBarReader(settings: FitSettings): void {
  const readBar = (): BarFrame | null => {
    const bar = document.querySelector(settings.barSelector)
    const style = bar ? getComputedStyle(bar) : null
    if (!bar || !style || style.display === 'none') return null
    const box = bar.getBoundingClientRect()
    const raised = Array.from(bar.querySelectorAll('*'), (part) => part.getBoundingClientRect()).filter(
      (part) => part.width > 0 && part.height > 0 && part.top < box.top,
    )
    const parts = [box, ...raised].map(({ left, right, top }) => ({ left, right, top }))
    return { left: box.left, width: box.width, bottom: box.bottom, position: style.position, parts }
  }
  const overlapWithBar = (box: DOMRect): number => {
    const parts = readBar()?.parts ?? []
    const over = parts.filter((part) => box.right > part.left && box.left < part.right)
    return Math.max(Number.NEGATIVE_INFINITY, ...over.map((part) => box.bottom - part.top))
  }
  window.__fitBar = { readBar, overlapWithBar }
}

/** `__fitReader`: `readFrame` measures a frame, and `startRecording` records one on every
 * animation frame until `isRecording` is off. A page opened by its address starts recording
 * at once when that was asked for before it loaded. */
export function installFrameReader(settings: FitSettings): void {
  const readFrame = (): Frame => {
    const client = document.documentElement.clientWidth
    const scroll = document.documentElement.scrollWidth
    const isWide = scroll > client + settings.slackPx
    return {
      client,
      inner: window.innerWidth,
      scroll,
      innerHeight: window.innerHeight,
      bar: window.__fitBar.readBar(),
      wide: isWide ? window.__fitFinders.findWide(client) : [],
      cut: document.body ? window.__fitFinders.findCut(client) : [],
    }
  }
  const startRecording = (): void => {
    const reader = window.__fitReader
    reader.frames = []
    reader.isRecording = true
    const tick = (): void => {
      if (!reader.isRecording) return
      reader.frames.push(reader.readFrame())
      requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
  }
  window.__fitReader = { readFrame, startRecording, frames: [], isRecording: false }
  if (window.__fitStartWhenReady) startRecording()
}

/** Run by `page.evaluate`: main's last block (the page's foot), the page scrolled to its
 * end. Null where there is no bar or no main (outside the app). */
export function readFootBlock(settings: FitSettings): FootBlock | null {
  window.scrollTo(0, document.documentElement.scrollHeight)
  const main = document.querySelector('main')
  if (!window.__fitBar.readBar() || !main) return null
  const isBlock = (element: Element): boolean => {
    const box = element.getBoundingClientRect()
    const position = getComputedStyle(element).position
    return box.height > settings.hiddenBoxPx && position !== 'fixed' && position !== 'absolute'
  }
  const blocks = Array.from(main.children).filter(isBlock)
  const last = blocks[blocks.length - 1]
  if (last === undefined) return null // nothing on the page to cover
  // The block is the page's root; its last card or section names where the foot is.
  const inner = Array.from(last.children).filter(isBlock)
  const named = inner[inner.length - 1] ?? last
  const text = (named.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, settings.textChars)
  return { overlap: Math.round(window.__fitBar.overlapWithBar(last.getBoundingClientRect())), text }
}

/** Run by `page.evaluate`: the page's lowest link or button on screen (the one nearest the
 * bar; a visually hidden input doesn't count), whether it sits clear of the bar and takes a
 * tap. Null when there is no bar, nothing to tap, or a sheet over the page. */
export function readLowestTap(settings: FitSettings & { tinyTapPx: number }): LowestTap | null {
  window.scrollTo(0, document.documentElement.scrollHeight)
  const client = document.documentElement.clientWidth
  const isTappable = (box: DOMRect): boolean =>
    box.width > settings.tinyTapPx &&
    box.height > settings.tinyTapPx &&
    box.left >= 0 &&
    box.right <= client + settings.slackPx
  const taps = Array.from(document.querySelectorAll('main a, main button, main input, main select'))
    .map((element) => ({ element, box: element.getBoundingClientRect() }))
    .filter(({ box }) => isTappable(box))
  // A sheet over the page (Assets' notice, opened at once while Assets is off) covers it on
  // purpose; the sheet is measured as part of the frame.
  const isUnderSheet = document.querySelector('[role=dialog][aria-modal=true]') !== null
  if (!window.__fitBar.readBar() || taps.length === 0 || isUnderSheet) return null
  const { element, box } = taps.reduce((lowest, tap) => (tap.box.bottom > lowest.box.bottom ? tap : lowest))
  const overlap = Math.round(window.__fitBar.overlapWithBar(box))
  // A page whose foot is text or a chart leaves its lowest link above the screen: bring it
  // into view, as a person would scroll to it, then see what a tap at its centre lands on.
  element.scrollIntoView({ block: 'center' })
  const shown = element.getBoundingClientRect()
  const hit = document.elementFromPoint(shown.left + shown.width / 2, shown.top + shown.height / 2)
  return {
    overlap,
    isOnTop: hit !== null && (hit === element || element.contains(hit)),
    text: (element.textContent ?? '').trim().slice(0, settings.textChars),
  }
}

/** Run by `page.evaluate`: px by which main's bottom padding falls short of the bar's height
 * (0 when it has the room, or there is no bar or main). A page too short to reach the bar
 * passes the foot check, so this keeps it honest: its room is there for when it grows. */
export function readFootRoomShort(settings: FitSettings): number {
  const main = document.querySelector('main')
  const bar = document.querySelector(settings.barSelector)
  if (!main || !bar || getComputedStyle(bar).display === 'none') return 0
  const padding = parseFloat(getComputedStyle(main).paddingBottom)
  return Math.max(0, Math.round(bar.getBoundingClientRect().height - padding))
}
