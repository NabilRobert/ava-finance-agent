// What breathes still fits at its largest (bug 146). The fit check judges an endless animation
// where it is in the frame it reads (support/fitPage.ts: movingElements), so a button that
// grows past its box only at the peak of its breath failed one run in many, by chance. Here
// every endless animation is held at its peak, halfway through (motion.css: dc-breathe), and
// the pages a new person sees first are measured at the narrowest phone with the largest text.
import type { Page } from '@playwright/test'
import { expect, test } from '../support/fixtures'
import { problemsIn, settle } from '../support/fit'
import { PHONE_SIZES, TEXT_SCALES, phoneContext } from '../support/phone'
import { signInAdmin } from '../support/phoneWalk'

const [NARROW] = PHONE_SIZES
const LARGEST_TEXT = TEXT_SCALES[TEXT_SCALES.length - 1]
const PEAK_SHARE = 0.5 // a breath is largest halfway through
// Empty for a new person: Home's first steps, the empty list, Assets switched off, and the
// sheet that waits for assets, each with a breathing button.
const FIRST_PAGES = ['/', '/entries', '/assets', '/sheet']

/** Holds every endless animation at its peak; returns how many there were. */
async function holdBreathsAtPeak(page: Page): Promise<number> {
  return page.evaluate((share) => {
    const endless = document
      .getAnimations()
      .filter((animation) => animation.effect?.getComputedTiming().iterations === Infinity)
    for (const animation of endless) {
      const duration = Number(animation.effect?.getComputedTiming().duration ?? 0)
      animation.pause()
      animation.currentTime = duration * share
    }
    return endless.length
  }, PEAK_SHARE)
}

test('breathing buttons fit at their largest, at 360 wide with the largest text', async ({ browser, stack, yosan }) => {
  const context = await phoneContext(browser, stack.web, NARROW, LARGEST_TEXT)
  const page = await context.newPage()
  await signInAdmin(page, yosan)
  let held = 0
  for (const path of FIRST_PAGES) {
    await page.goto(path)
    await settle(page)
    held += await holdBreathsAtPeak(page)
    const frame = await page.evaluate(() => window.__fitReader.readFrame())
    expect.soft(problemsIn(frame), `${path}, held at the peak`).toEqual([])
  }
  expect(held, 'no breathing button was found to hold').toBeGreaterThan(0)
  await context.close()
})
