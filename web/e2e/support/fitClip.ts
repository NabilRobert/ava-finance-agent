// In the page, for the phone fit journey: which box cuts a piece of content off, and the two
// finders built on it (support/fitPage.ts says how these scripts share their tools).
// - `findWide`: what makes the page wider than the screen.
// - `findCut`: what runs past the box that clips it (a page opened from More and the sign-in
//   layout clip sideways, a card may hide its overflow), where no scroll box reaches it.
// Each names the first piece in a chain that sticks out, whose parent still fits.
import type { FitSettings } from './fitPage'

/** `__fitClipOf`: the box that clips a piece of content, honouring how CSS clips: a box
 * clips the content it contains, so an absolute box escapes ancestors up to its positioned
 * one, and a fixed box all but a transformed one. */
export function installClipFinder(settings: FitSettings): void {
  type Escape = 'none' | 'to-positioned' | 'to-transformed'
  // Tailwind's overflow-y-auto leaves overflow-x visible, which the browser then computes as
  // auto: a list that scrolls up and down looks as if it scrolled sideways. Only a box that
  // asks for sideways scrolling itself counts: with its overflow-y forced to visible for a
  // moment, its overflow-x stays auto or scroll. Nothing is drawn or laid out in between.
  const declaresSidewaysScroll = (box: Element): boolean => {
    if (!(box instanceof HTMLElement)) return false
    const saved = box.getAttribute('style')
    box.style.setProperty('overflow-y', 'visible', 'important')
    const isDeclared = getComputedStyle(box).overflowX !== 'visible'
    if (saved === null) box.removeAttribute('style')
    else box.setAttribute('style', saved)
    return isDeclared
  }
  const verdictOf = (box: Element, style: CSSStyleDeclaration, isMoved: boolean) => {
    const isScroll = style.overflowX === 'auto' || style.overflowX === 'scroll'
    const isOnPurpose = style.textOverflow === 'ellipsis' || box.clientWidth <= settings.hiddenBoxPx
    if (isOnPurpose || (isScroll && declaresSidewaysScroll(box)))
      return { kind: 'reachable' as const, left: 0, right: 0, isMoved }
    const left = box.getBoundingClientRect().left + box.clientLeft
    return { kind: 'clip' as const, left, right: left + box.clientWidth, isMoved }
  }
  const escapeOf = (position: string): Escape =>
    position === 'absolute' ? 'to-positioned' : position === 'fixed' ? 'to-transformed' : 'none'
  const isContaining = (style: CSSStyleDeclaration, escape: Escape): boolean => {
    if (escape === 'none') return true
    if (style.transform !== 'none') return true
    return escape === 'to-positioned' && style.position !== 'static'
  }
  window.__fitClipOf = (node, moving) => {
    let escape = node instanceof Element ? escapeOf(getComputedStyle(node).position) : 'none'
    let isMoved = node instanceof Element && moving.has(node)
    for (let box = node.parentElement; box && box !== document.documentElement; box = box.parentElement) {
      const style = getComputedStyle(box)
      if (isContaining(style, escape)) {
        if (style.overflowX !== 'visible') return verdictOf(box, style, isMoved)
        escape = escapeOf(style.position)
      }
      if (moving.has(box)) isMoved = true
    }
    return { kind: 'screen', left: 0, right: Infinity, isMoved }
  }
}

/** `__fitFinders`: `findWide` and `findCut`, each naming at most `namedMax` pieces. */
export function installFinders(settings: FitSettings): void {
  const isOutside = (box: DOMRect, left: number, right: number): boolean =>
    box.right > right + settings.slackPx || box.left < left - settings.slackPx
  // What widens the page: content past the screen's edge that no box clips (text cut short
  // inside a truncated title is past the edge too, but it isn't the cause).
  const findWide = (client: number): string[] => {
    const moving = window.__fitGeometry.movingElements()
    return window
      .__fitOutsideParents(client)
      .filter(({ box, parentBox }) => isOutside(box, 0, client) && !isOutside(parentBox, 0, client))
      .filter(({ node }) => window.__fitClipOf(node, moving).kind === 'screen')
      .slice(0, settings.namedMax)
      .map(({ node }) => window.__fitGeometry.nameOf(node))
  }
  const isSpilled = (node: Element | Text, box: DOMRect, moving: Set<Element>): boolean => {
    const edge = window.__fitEdgeOf(node, moving)
    return edge !== null && isOutside(box, edge.left, edge.right)
  }
  // Why a piece of content doesn't fit, or null when it does. Moved by an animation, it is
  // judged by its width alone (it fits wherever it lands if it is no wider than the box);
  // settled, by where it is. Inside a scroll box, an ellipsis or a hidden box, it fits.
  const whyUnfit = (node: Element | Text, box: DOMRect, moving: Set<Element>): string | null => {
    const element = node instanceof Element ? node : node.parentElement
    if (element && getComputedStyle(element).visibility === 'hidden') return null
    const clip = window.__fitClipOf(node, moving)
    if (clip.kind === 'reachable') return null
    const isCut = clip.isMoved
      ? box.width > clip.right - clip.left + settings.slackPx
      : isOutside(box, clip.left, clip.right)
    if (isCut) return ''
    return isSpilled(node, box, moving) ? ' (spills out of its box)' : null
  }
  const findCut = (client: number): string[] => {
    const moving = window.__fitGeometry.movingElements()
    const reported: { node: Element | Text; why: string }[] = []
    for (const { node, box } of window.__fitOutsideParents(client)) {
      if (reported.length >= settings.namedMax) break
      if (reported.some((outer) => outer.node.contains(node))) continue
      const why = whyUnfit(node, box, moving)
      if (why !== null) reported.push({ node, why })
    }
    return reported.map(({ node, why }) => `${window.__fitGeometry.nameOf(node)}${why}`)
  }
  window.__fitFinders = { findWide, findCut }
}

/** `__fitEdgeOf`: the nearest box with a visible edge (a border or a background: a card, a
 * confirm box, a button) around a piece of content, which it must not spill out of, even on
 * screen. Null when none is found before a box that clips (judged as cut off instead), for a
 * box placed over others on purpose (absolute or fixed: a menu, a badge), and while an
 * animation moves it (judged once settled). The page's own background doesn't count.
 * "Moves it" includes an animation on a box further out that carries the content and its
 * edge together (a page's blocks sliding in from More): a shared move can't open a gap
 * between them, yet WebKit has measured one mid-slide (CI, /admin/activity: a segmented
 * option 21px into the 32px push, outside its own track for one frame, inside it once
 * settled). The settled frame still judges every spill. */
export function installEdgeFinder(): void {
  const hasVisibleEdge = (style: CSSStyleDeclaration): boolean => {
    const hasBorder = parseFloat(style.borderLeftWidth) > 0 || parseFloat(style.borderRightWidth) > 0
    const isTransparent = style.backgroundColor === 'rgba(0, 0, 0, 0)' || style.backgroundColor === 'transparent'
    return hasBorder || !isTransparent || style.backgroundImage !== 'none'
  }
  const isMovedFromOutside = (edge: Element, moving: Set<Element>): boolean => {
    for (let box = edge.parentElement; box && box !== document.body; box = box.parentElement) {
      if (moving.has(box)) return true
    }
    return false
  }
  const isPlacedOverOrMoving = (node: Element | Text, moving: Set<Element>): boolean => {
    if (!(node instanceof Element)) return false
    const position = getComputedStyle(node).position
    return position === 'absolute' || position === 'fixed' || moving.has(node)
  }
  window.__fitEdgeOf = (node, moving) => {
    if (isPlacedOverOrMoving(node, moving)) return null
    for (let box = node.parentElement; box && box !== document.body; box = box.parentElement) {
      const style = getComputedStyle(box)
      if (style.overflowX !== 'visible' || moving.has(box)) return null
      if (hasVisibleEdge(style)) return isMovedFromOutside(box, moving) ? null : box.getBoundingClientRect()
    }
    return null
  }
}
