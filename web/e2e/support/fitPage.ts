// The measures that run inside the page for the phone fit journey (support/fit.ts reads
// them). Playwright sends each init script as one function's source, so a function here sees
// only what it defines or is given: the settings come in as an argument, and the scripts
// share their tools through `window.__fit*`, looked up when called (the order in which init
// scripts run is not defined).
// What counts as content: every element, and every run of text, since a word with no place
// to break spills out of its element while the element itself still fits.

export interface FitSettings {
  slackPx: number // sub-pixel rounding
  namedMax: number // how many pieces of content a message names
  textChars: number // how much of a piece's text a message quotes
  classChars: number // how much of its class list
  hiddenBoxPx: number // a clipping box this narrow is visually hidden (sr-only) on purpose
  barSelector: string
}

export interface BarFrame {
  left: number
  width: number
  bottom: number
  position: string // its computed position: "fixed" keeps it at the screen's foot
  parts: { left: number; right: number; top: number }[] // the bar, and what rises above it
}

export interface Frame {
  client: number // the screen's width in CSS px (the layout viewport)
  inner: number // the visible width: wider than client once the browser zooms out
  scroll: number // the page's width
  innerHeight: number
  bar: BarFrame | null // null: no bottom bar shown
  wide: string[] // what sticks out, when the page is too wide
  cut: string[] // what runs past the box that clips it, where no one can scroll to it
}

type Content = Element | Text

interface Placed {
  node: Content
  box: DOMRect
  parentBox: DOMRect
}

// Where content may reach before it is cut off. `screen`: no box clips it (only the screen's
// left edge does: a page never scrolls left of 0). `reachable`: a sideways scroll box, a box
// that ends its text in "…", or a visually hidden one holds it, so nothing is lost.
interface ClipVerdict {
  kind: 'screen' | 'reachable' | 'clip'
  left: number
  right: number
  isMoved: boolean // a running animation moves the content within that box
}

interface Geometry {
  boxOf: (node: Content) => DOMRect
  nameOf: (node: Content) => string
  movingElements: () => Set<Element>
}

interface FrameReader {
  readFrame: () => Frame
  startRecording: () => void
  frames: Frame[]
  isRecording: boolean
}

declare global {
  interface Window {
    __fitGeometry: Geometry
    __fitOutsideParents: (client: number) => Placed[]
    __fitClipOf: (node: Content, moving: Set<Element>) => ClipVerdict
    __fitEdgeOf: (node: Content, moving: Set<Element>) => DOMRect | null
    __fitFinders: { findWide: (client: number) => string[]; findCut: (client: number) => string[] }
    __fitBar: { readBar: () => BarFrame | null; overlapWithBar: (box: DOMRect) => number }
    __fitReader: FrameReader
    __fitStartWhenReady?: boolean // true: recording was asked for before the reader was installed; unset: not asked
  }
}

/** Boxes, names and motion: `boxOf` measures an element or a run of text, `nameOf` names it
 * for a message, `movingElements` lists what a running animation moves. */
export function installGeometry(settings: FitSettings): void {
  const range = document.createRange()
  const boxOf = (node: Content): DOMRect => {
    if (node instanceof Element) return node.getBoundingClientRect()
    range.selectNodeContents(node)
    return range.getBoundingClientRect()
  }
  const nameOf = (node: Content): string => {
    const element = node instanceof Element ? node : node.parentElement
    const box = boxOf(node)
    const where = element?.closest('[data-test]')?.getAttribute('data-test') ?? ''
    const text = (node.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, settings.textChars)
    const classes = (element?.getAttribute('class') ?? '').slice(0, settings.classChars)
    const tag = node instanceof Element ? node.tagName.toLowerCase() : `text in ${element?.tagName.toLowerCase()}`
    return `${tag}[${where}] ${Math.round(box.width)}px at ${Math.round(box.left)} "${text}" .${classes}`
  }
  // A page's slide-in or a sheet's rise: where its content is now is not where it settles.
  // Endless animations (a pattern's drift, a pulsing dot) never settle, so they don't count.
  const movingElements = (): Set<Element> => {
    const moving = new Set<Element>()
    for (const animation of document.getAnimations()) {
      const target = animation.effect instanceof KeyframeEffect ? animation.effect.target : null
      const isEndless = animation.effect?.getComputedTiming().iterations === Infinity
      if (target && animation.playState === 'running' && !isEndless) moving.add(target)
    }
    return moving
  }
  window.__fitGeometry = { boxOf, nameOf, movingElements }
}

/** `__fitOutsideParents`: the content that sits outside its parent's box or the screen. Only
 * it can be cut off or widen the page; content inside its parent is judged with the parent.
 * Left out: the bottom bar (its own checks are in the frame), what an <svg> draws inside its
 * own viewport (a spinning ring's corners), and visually hidden content (sr-only's 1px box). */
export function installContentWalk(settings: FitSettings): void {
  const isOutside = (inner: DOMRect, left: number, right: number): boolean =>
    inner.right > right + settings.slackPx || inner.left < left - settings.slackPx
  const skipBarAndBlanks = (node: Node): number => {
    if (node instanceof Element && node.matches(settings.barSelector)) return NodeFilter.FILTER_REJECT
    if (node.parentElement instanceof SVGElement) return NodeFilter.FILTER_REJECT
    if (node instanceof Text && (node.textContent ?? '').trim() === '') return NodeFilter.FILTER_SKIP
    return NodeFilter.FILTER_ACCEPT
  }
  // Not drawn: display none, an empty box, or sr-only's.
  const isDrawn = (box: DOMRect): boolean =>
    box.width > 0 && (box.width > settings.hiddenBoxPx || box.height > settings.hiddenBoxPx)
  const outsideParents = (client: number): Placed[] => {
    const { boxOf } = window.__fitGeometry
    const parentBoxes = new Map<Element, DOMRect>()
    const placed: Placed[] = []
    const shown = NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT
    const walker = document.createTreeWalker(document.body, shown, { acceptNode: skipBarAndBlanks })
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement
      if (!parent || !(node instanceof Element || node instanceof Text)) continue
      const box = boxOf(node)
      if (!isDrawn(box)) continue
      const parentBox = parentBoxes.get(parent) ?? parent.getBoundingClientRect()
      parentBoxes.set(parent, parentBox)
      const isOut = isOutside(box, 0, client) || isOutside(box, parentBox.left, parentBox.right)
      if (isOut) placed.push({ node, box, parentBox })
    }
    return placed
  }
  window.__fitOutsideParents = outsideParents
}
