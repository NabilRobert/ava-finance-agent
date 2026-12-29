// What the phone fit journey measures (specs/phoneFit.spec.ts), frame by frame while a page
// opens and loads, and once it has settled:
// - the page is no wider than the screen (scrollWidth ≤ clientWidth), and the browser has
//   not zoomed out to fit it (innerWidth = clientWidth);
// - no element or text runs past the box that clips it, where no scroll box reaches it;
// - the bottom bar, where there is one, is fixed, spans the screen and sits at its foot;
// - once scrolled to the end, the page's foot and its lowest link or button sit clear of it.
// A failure names the first element or text in each chain that sticks out, so the cause is
// in the message rather than in a screenshot. The measuring runs in the page (fitPage.ts,
// fitClip.ts and fitFrame.ts), installed as init scripts by `installFitMeasures`.
import type { BrowserContext, Disposable, Page, Request } from '@playwright/test'
import { installClipFinder, installEdgeFinder, installFinders } from './fitClip'
import {
  installBarReader,
  installFrameReader,
  readFootBlock,
  readFootRoomShort,
  readLowestTap,
  type LowestTap,
} from './fitFrame'
import { installContentWalk, installGeometry, type FitSettings, type Frame } from './fitPage'

export const BAR_SELECTOR = '[data-test=bottom-bar]' // BottomNav.vue
// The page-side scripts can't see this module, so they get these values as their argument.
const SETTINGS: FitSettings = {
  slackPx: 1, // sub-pixel rounding
  namedMax: 6, // enough to see a pattern, few enough to read
  textChars: 40,
  classChars: 80,
  hiddenBoxPx: 1, // Tailwind's sr-only is a 1px box
  barSelector: BAR_SELECTOR,
}
// A box this small is a visually hidden input or an empty link, not something a person taps.
const TINY_TAP_PX = 4

/** The page-side measures, in every page of the context, before the page's own scripts. */
export async function installFitMeasures(context: BrowserContext): Promise<void> {
  const installs = [installGeometry, installContentWalk, installClipFinder, installEdgeFinder, installFinders]
  for (const install of [...installs, installBarReader, installFrameReader])
    await context.addInitScript(install, SETTINGS)
}

const BLANK_PAGE = 'about:blank'
const hasReader = (page: Page): Promise<boolean> => page.evaluate(() => '__fitReader' in window)
const missingReader = (page: Page): string =>
  `the fit reader isn't installed in ${page.url()}: open the page from a phoneContext (installFitMeasures)`

// A page opened by its address is a new document: this script, added while recording, has it
// record from its own first frame too.
const recordingNextDocuments = new WeakMap<Page, Disposable>()

/** Starts recording a frame on every animation frame, here and in pages opened next, until
 * `stopFrames`. */
export async function startFrames(page: Page): Promise<void> {
  // A new tab's first blank page has no reader in WebKit (init scripts skip it there); the
  // script below starts recording in the page it opens next, which is the one measured.
  if (await hasReader(page)) await page.evaluate(() => window.__fitReader.startRecording())
  else if (page.url() !== BLANK_PAGE) throw new Error(missingReader(page))
  const script = await page.addInitScript(() => {
    window.__fitStartWhenReady = true // for the reader, if it is installed after this script
    if ('__fitReader' in window) window.__fitReader.startRecording()
  })
  recordingNextDocuments.set(page, script)
}

/** The frames recorded since `startFrames` (in the page that is open now), and one more. */
export async function stopFrames(page: Page): Promise<Frame[]> {
  await recordingNextDocuments.get(page)?.dispose()
  recordingNextDocuments.delete(page)
  if (!(await hasReader(page))) throw new Error(missingReader(page))
  return page.evaluate(() => {
    const reader = window.__fitReader
    reader.isRecording = false
    return [...reader.frames, reader.readFrame()]
  })
}

function barProblems(frame: Frame): string[] {
  const bar = frame.bar
  if (!bar) return []
  const problems: string[] = []
  if (bar.position !== 'fixed') problems.push(`bottom bar is position: ${bar.position}, not fixed`)
  if (Math.abs(bar.left) > SETTINGS.slackPx || Math.abs(bar.width - frame.client) > SETTINGS.slackPx)
    problems.push(`bottom bar ${Math.round(bar.width)}px wide at ${Math.round(bar.left)}`)
  if (Math.abs(bar.bottom - frame.innerHeight) > SETTINGS.slackPx)
    problems.push(`bottom bar ends at ${Math.round(bar.bottom)}, the screen at ${frame.innerHeight}`)
  return problems
}

/** What is wrong in a frame, in words; empty when it fits. */
export function problemsIn(frame: Frame): string[] {
  const problems: string[] = []
  if (frame.cut.length > 0) problems.push(`doesn't fit its box: ${frame.cut.join(' | ')}`)
  if (frame.scroll > frame.client + SETTINGS.slackPx)
    problems.push(`page ${frame.scroll}px wide on a ${frame.client}px screen: ${frame.wide.join(' | ')}`)
  if (frame.inner > frame.client + SETTINGS.slackPx)
    problems.push(`zoomed out: ${frame.inner}px shown on ${frame.client}px`)
  return [...problems, ...barProblems(frame)]
}

// How bad a frame is: px past the screen's edges, plus one per other problem.
const severityOf = (frame: Frame): number =>
  Math.max(frame.scroll, frame.inner, frame.bar ? frame.bar.width : 0) -
  frame.client +
  (frame.bar ? Math.abs(frame.bar.bottom - frame.innerHeight) : 0) +
  frame.cut.length +
  (frame.bar && frame.bar.position !== 'fixed' ? 1 : 0)

/** What went wrong while a page opened: the worst frame's problems, and the last frame's
 * when they differ (a slide-in that sticks out only while it plays, or a page that stays
 * wide). `isInApp`: a signed-in page at a phone's width, which must show the bottom bar. */
export function problemsWhileOpening(frames: Frame[], isInApp: boolean): string[] {
  const last = frames[frames.length - 1]
  const worst = frames.reduce((most, frame) => (severityOf(frame) > severityOf(most) ? frame : most), last)
  const whileOpening = problemsIn(worst).map((problem) => `while opening: ${problem}`)
  const settled = problemsIn(last).map((problem) => `settled: ${problem}`)
  if (isInApp && !last.bar) settled.push(`settled: no bottom bar (${BAR_SELECTOR}) on a signed-in page`)
  return worst === last ? settled : [...whileOpening, ...settled]
}

export interface Foot {
  under: string | null // the page's foot ending under the bar, in words; null when it is clear
  roomShort: number // px main's bottom padding lacks against the bar's height; 0: room enough
  tap: LowestTap | null // null: no bar, or nothing to tap
}

/** The page scrolled to its end: whether main's last block ends clear of the bar (and of the
 * raised Ask button, over the middle), and the lowest link or button. */
export async function readFoot(page: Page): Promise<Foot> {
  const block = await page.evaluate(readFootBlock, SETTINGS)
  const tap = await page.evaluate(readLowestTap, { ...SETTINGS, tinyTapPx: TINY_TAP_PX })
  const roomShort = await page.evaluate(readFootRoomShort, SETTINGS)
  const under =
    block && block.overlap > 0 ? `the page's foot "${block.text}" ends ${block.overlap}px under the bar` : null
  return { under, roomShort, tap }
}

const openRequests = new WeakMap<Page, Set<Request>>()
const startedRequests = new WeakMap<Page, { count: number }>()
const QUIET_MS = 300 // no request for this long: the page has what it asked for
// Then nothing moving and no request for this long. A busy runner can act on an answer
// 400ms after it came, and its block's entrance only then starts (bug 193).
const HOLD_MS = 500
const SETTLE_TIMEOUT_MS = 20_000
const POLL_MS = 50 // how often settle looks again
const REQUESTS_TIMEOUT_MS = 10_000
const ANIMATIONS_TIMEOUT_MS = 5_000

/** Counts the page's requests in flight, for `settle`. A page of the app keeps one window,
 * so the browser's own "network idle" was reached at the first load and says nothing later. */
export function watchRequests(page: Page): void {
  const open = new Set<Request>()
  const started = { count: 0 }
  openRequests.set(page, open)
  startedRequests.set(page, started)
  page.on('request', (request) => {
    open.add(request)
    started.count += 1
  })
  page.on('requestfinished', (request) => open.delete(request))
  page.on('requestfailed', (request) => open.delete(request))
}

async function untilQuiet(page: Page): Promise<void> {
  const open = openRequests.get(page) ?? new Set<Request>()
  const deadline = Date.now() + REQUESTS_TIMEOUT_MS
  let quietSince = Date.now()
  while (Date.now() - quietSince < QUIET_MS) {
    if (Date.now() > deadline) {
      const urls =
        Array.from(open, (request) => request.url()).join(', ') || 'none open now, but new ones kept starting'
      throw new Error(`settle: requests never went quiet for ${QUIET_MS}ms within ${REQUESTS_TIMEOUT_MS}ms: ${urls}`)
    }
    if (open.size > 0) quietSince = Date.now()
    await page.waitForTimeout(POLL_MS)
  }
}

// Both run in the page, so each stands alone. The page's finite animations still running:
function isStill(): boolean {
  return document
    .getAnimations()
    .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
    .every((animation) => animation.playState !== 'running')
}

// ...and, when they never stop, which they are, by name and element.
function runningAnimations(): string[] {
  return document
    .getAnimations()
    .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
    .filter((animation) => animation.playState === 'running')
    .map((animation) => {
      const target = animation.effect instanceof KeyframeEffect ? animation.effect.target : null
      const name = animation instanceof CSSAnimation ? animation.animationName : 'transition'
      return `${name} on ${target?.tagName.toLowerCase()}.${target?.getAttribute('class') ?? ''}`
    })
}

// In the page: whether nothing finite moves for `holdMs`, looked at on every frame.
function holdsStill(holdMs: number): Promise<boolean> {
  const isMoving = (): boolean =>
    document
      .getAnimations()
      .some(
        (animation) =>
          animation.effect?.getComputedTiming().iterations !== Infinity && animation.playState === 'running',
      )
  const end = performance.now() + holdMs
  return new Promise((done) => {
    const look = (): void => {
      if (isMoving()) done(false)
      else if (performance.now() >= end) done(true)
      else requestAnimationFrame(look)
    }
    look()
  })
}

async function untilStill(page: Page): Promise<void> {
  try {
    await page.waitForFunction(isStill, null, { timeout: ANIMATIONS_TIMEOUT_MS })
  } catch {
    const still = await page.evaluate(runningAnimations)
    throw new Error(`settle: animations still running after ${ANIMATIONS_TIMEOUT_MS}ms: ${still.join(' | ')}`)
  }
}

/** Waits until the page has its answers and its animations have finished (the page's
 * arrival, a sheet's rise), and stays so for HOLD_MS, so a block drawn late from an answer
 * is waited for too. Endless ones (the patterns' drift, a pulsing dot) are left out. Fails,
 * saying what it waited on, when either never ends. */
export async function settle(page: Page): Promise<void> {
  const started = startedRequests.get(page) ?? { count: 0 }
  const deadline = Date.now() + SETTLE_TIMEOUT_MS
  for (;;) {
    await untilQuiet(page)
    await untilStill(page)
    const before = started.count
    if ((await page.evaluate(holdsStill, HOLD_MS)) && started.count === before) return
    if (Date.now() > deadline) throw new Error(`settle: the page kept changing for ${SETTLE_TIMEOUT_MS}ms`)
  }
}
