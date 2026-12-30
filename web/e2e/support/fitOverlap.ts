// Text lying on other text, for the phone fit journey: with larger text, a row of a fixed
// height no longer holds its lines, and they run into the next row (bug 262, Home's first
// steps). The width measures (fitClip.ts) don't see it, as every line is still inside the
// screen. Judged once, on the settled page: a frame of a page sliding in proves nothing.
import type { Page } from '@playwright/test'

interface Line {
  text: Node
  left: number
  right: number
  top: number
  bottom: number
  height: number // the whole line's, also where part of it is hidden
}

interface OverlapSettings {
  textChars: number // how much of each text a message quotes
  coveredShare: number // of the lower line's height, before it counts
  slackPx: number // sideways, sub-pixel rounding
}

// Lines set close together (a display heading's) share a few px of their boxes and still read
// well; a third of a line's height is where letters touch.
const SETTINGS: OverlapSettings = { textChars: 40, coveredShare: 1 / 3, slackPx: 1 }

// Run in the page: every line of text in main, against every line of another text.
function overlaidText(settings: OverlapSettings): string[] {
  // Only what a person sees of a line: a rolling number hides its other digits above and
  // below its box (OdometerAmount.vue), and a screen reader's copy sits in a box of 1px.
  const seenOf = (text: Node, box: DOMRect): Line => {
    const seen = { text, left: box.left, right: box.right, top: box.top, bottom: box.bottom, height: box.height }
    for (let parent = text.parentElement; parent; parent = parent.parentElement) {
      const { overflow, clipPath } = getComputedStyle(parent)
      if (overflow === 'visible' && clipPath === 'none') continue
      const clip = parent.getBoundingClientRect()
      seen.left = Math.max(seen.left, clip.left)
      seen.right = Math.min(seen.right, clip.right)
      seen.top = Math.max(seen.top, clip.top)
      seen.bottom = Math.min(seen.bottom, clip.bottom)
    }
    return seen
  }
  const walker = document.createTreeWalker(document.querySelector('main') ?? document.body, NodeFilter.SHOW_TEXT)
  const range = document.createRange()
  const lines: Line[] = []
  for (let text = walker.nextNode(); text; text = walker.nextNode()) {
    const isShown = text.parentElement?.checkVisibility({ opacityProperty: true, visibilityProperty: true })
    if ((text.textContent ?? '').trim() === '' || !isShown) continue
    range.selectNodeContents(text)
    lines.push(...Array.from(range.getClientRects(), (box) => seenOf(text, box)))
  }
  const quote = (text: Node): string => `"${(text.textContent ?? '').trim().slice(0, settings.textChars)}"`
  const liesOn = (one: Line, other: Line): boolean => {
    const across = Math.min(one.right, other.right) - Math.max(one.left, other.left)
    const down = Math.min(one.bottom, other.bottom) - Math.max(one.top, other.top)
    const height = Math.min(one.height, other.height)
    return across > settings.slackPx && down > settings.slackPx && down > height * settings.coveredShare
  }
  const found = lines.flatMap((one, index) =>
    lines
      .slice(index + 1)
      .filter((other) => other.text !== one.text && liesOn(one, other))
      .map((other) => `${quote(one.text)} lies on ${quote(other.text)}`),
  )
  return [...new Set(found)]
}

/** Which texts on the settled page lie on one another, in words; empty when none do. */
export const readOverlaidText = (page: Page): Promise<string[]> => page.evaluate(overlaidText, SETTINGS)
