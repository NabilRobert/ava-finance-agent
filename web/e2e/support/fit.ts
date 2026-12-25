// What the phone fit journey measures (specs/phoneFit.spec.ts), frame by frame while a page
// opens and loads, and once it has settled:
// - the page is no wider than the screen (scrollWidth ≤ clientWidth), and the browser has
//   not zoomed out to fit it (innerWidth = clientWidth);
// - the bottom bar, where there is one, spans the screen and sits at its foot.
// A failure names the first element in each chain that sticks out, so the cause is in the
// message rather than in a screenshot.
import type { Page, Request } from '@playwright/test'

export interface Frame {
  client: number // the screen's width in CSS px (the layout viewport)
  inner: number // the visible width: wider than client once the browser zooms out
  scroll: number // the page's width
  innerHeight: number
  bar: { left: number; width: number; bottom: number } | null // null: no bottom bar shown
  wide: string[] // what sticks out, when the page is too wide
}

const SLACK_PX = 1 // sub-pixel rounding

interface FrameWindow {
  __readFrame: () => Frame
  __frames: Frame[]
  __recording: boolean
}

/** Installed in every page by phoneContext (an init script, so the page's CSP allows it):
 * `__readFrame` measures a frame; `__frames` records one per animation frame while
 * `__recording` is on. One function, so Playwright can send it whole. */
export function installFrameReader(): void {
  const store = window as unknown as FrameWindow
  const sticksOut = (el: Element, client: number): boolean => {
    const box = el.getBoundingClientRect()
    return box.width > 0 && (box.right > client + 1 || box.left < -1)
  }
  const describe = (el: Element): string => {
    const box = el.getBoundingClientRect()
    const where = el.closest('[data-test]')?.getAttribute('data-test') ?? ''
    const text = (el.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 40)
    const classes = (el.getAttribute('class') ?? '').slice(0, 80)
    return `${el.tagName.toLowerCase()}[${where}] ${Math.round(box.width)}px at ${Math.round(box.left)} "${text}" .${classes}`
  }
  const widest = (client: number): string[] =>
    Array.from(document.querySelectorAll('body *'))
      .filter((el) => !el.closest('nav.fixed') && sticksOut(el, client))
      .filter((el) => !sticksOut(el.parentElement ?? document.body, client))
      .slice(0, 6)
      .map(describe)
  store.__readFrame = () => {
    const client = document.documentElement.clientWidth
    const scroll = document.documentElement.scrollWidth
    const nav = document.querySelector('nav.fixed')
    const navBox = nav && getComputedStyle(nav).display !== 'none' ? nav.getBoundingClientRect() : null
    return {
      client,
      inner: window.innerWidth,
      scroll,
      innerHeight: window.innerHeight,
      bar: navBox ? { left: navBox.left, width: navBox.width, bottom: navBox.bottom } : null,
      wide: scroll > client + 1 ? widest(client) : [],
    }
  }
  store.__frames = []
  store.__recording = false
}

/** Starts recording a frame on every animation frame, until `stopFrames`. */
export async function startFrames(page: Page): Promise<void> {
  await page.evaluate(() => {
    const store = window as unknown as FrameWindow
    store.__frames = []
    store.__recording = true
    const tick = (): void => {
      if (!store.__recording) return
      store.__frames.push(store.__readFrame())
      requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
  })
}

/** The frames recorded since `startFrames` (in the page that is open now), and one more. */
export async function stopFrames(page: Page): Promise<Frame[]> {
  return page.evaluate(() => {
    const store = window as unknown as FrameWindow
    store.__recording = false
    return [...store.__frames, store.__readFrame()]
  })
}

/** One frame, now. */
export const frameNow = (page: Page): Promise<Frame> =>
  page.evaluate(() => (window as unknown as FrameWindow).__readFrame())

/** What is wrong in a frame, in words; empty when it fits. */
export function problemsIn(frame: Frame): string[] {
  const problems: string[] = []
  if (frame.scroll > frame.client + SLACK_PX)
    problems.push(`page ${frame.scroll}px wide on a ${frame.client}px screen: ${frame.wide.join(' | ')}`)
  if (frame.inner > frame.client + SLACK_PX) problems.push(`zoomed out: ${frame.inner}px shown on ${frame.client}px`)
  const bar = frame.bar
  if (bar && (Math.abs(bar.left) > SLACK_PX || Math.abs(bar.width - frame.client) > SLACK_PX))
    problems.push(`bottom bar ${Math.round(bar.width)}px wide at ${Math.round(bar.left)}`)
  if (bar && Math.abs(bar.bottom - frame.innerHeight) > SLACK_PX)
    problems.push(`bottom bar ends at ${Math.round(bar.bottom)}, the screen at ${frame.innerHeight}`)
  return problems
}

const overflowOf = (frame: Frame): number =>
  Math.max(frame.scroll, frame.inner, frame.bar ? frame.bar.width : 0) -
  frame.client +
  (frame.bar ? Math.abs(frame.bar.bottom - frame.innerHeight) : 0)

/** What went wrong while a page opened: the worst frame's problems, and the last frame's
 * when they differ (a slide-in that sticks out only while it plays, or a page that stays wide). */
export function problemsWhileOpening(frames: Frame[]): string[] {
  const last = frames[frames.length - 1]
  const worst = frames.reduce((most, frame) => (overflowOf(frame) > overflowOf(most) ? frame : most), last)
  const whileOpening = problemsIn(worst).map((problem) => `while opening: ${problem}`)
  const settled = problemsIn(last).map((problem) => `settled: ${problem}`)
  return worst === last ? settled : [...whileOpening, ...settled]
}

/** The page scrolled to its end: how far its last link or button sits below the bottom bar's
 * top edge (0 or less: clear of the bar), or null when there is no bar or nothing to tap. */
export async function lastTapBelowBar(page: Page): Promise<{ overlap: number; text: string } | null> {
  return page.evaluate(() => {
    window.scrollTo(0, document.documentElement.scrollHeight)
    const nav = document.querySelector('nav.fixed')
    const taps = Array.from(
      document.querySelectorAll('main a, main button:enabled, main input:enabled, main select:enabled'),
    ).filter((element) => element.getBoundingClientRect().height > 0)
    const last = taps[taps.length - 1]
    if (!nav || getComputedStyle(nav).display === 'none' || !last) return null
    const overlap = last.getBoundingClientRect().bottom - nav.getBoundingClientRect().top
    return { overlap: Math.round(overlap), text: (last.textContent ?? '').trim().slice(0, 40) }
  })
}

const openRequests = new WeakMap<Page, Set<Request>>()
const QUIET_MS = 300 // no request for this long: the page has what it asked for
const SETTLE_TIMEOUT_MS = 10_000

/** Counts the page's requests in flight, for `settle`. A page of the app keeps one window,
 * so the browser's own "network idle" was reached at the first load and says nothing later. */
export function watchRequests(page: Page): void {
  const open = new Set<Request>()
  openRequests.set(page, open)
  page.on('request', (request) => open.add(request))
  page.on('requestfinished', (request) => open.delete(request))
  page.on('requestfailed', (request) => open.delete(request))
}

async function untilQuiet(page: Page): Promise<void> {
  const open = openRequests.get(page)
  const deadline = Date.now() + SETTLE_TIMEOUT_MS
  let quietSince = Date.now()
  while (Date.now() < deadline && Date.now() - quietSince < QUIET_MS) {
    if (open && open.size > 0) quietSince = Date.now()
    await page.waitForTimeout(50)
  }
}

/** Waits until the page has its answers and its animations have finished (the page's
 * arrival, a sheet's rise). Endless ones (the patterns' drift, a pulsing dot) are left out. */
export async function settle(page: Page): Promise<void> {
  await untilQuiet(page)
  await page.waitForFunction(
    () =>
      document
        .getAnimations()
        .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
        .every((animation) => animation.playState !== 'running'),
    null,
    { timeout: 5_000 },
  )
}
