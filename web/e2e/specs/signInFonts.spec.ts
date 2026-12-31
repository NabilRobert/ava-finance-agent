// The first sign-in screen's buttons never move under a finger when the fonts arrive (bugs 294
// and 301). On a slow connection the words show first in a stand-in from the device's own fonts
// (src/stand-in-fonts.css), and ours can break them into a line more or less. So the buttons
// wait for the fonts (lib/fontsArrived.ts): here the font files are held back, then let through
// one by one, and every place a button was seen in is noted, frame by frame.
import type { Browser, Page } from '@playwright/test'
import type { Lang, Style } from '../../src/lib/preferences'
import { expect, test } from '../support/fixtures'
import { PHONE_SIZES, TEXT_SCALES, phoneContext, type PhoneSize } from '../support/phone'

const SIZES = [...PHONE_SIZES, { width: 412, height: 915 }] // the larger Android phones
const BUTTONS = ['choose-sign-in', 'choose-sign-up', 'chat-on-whatsapp']
const TESTED_LANGS: Lang[] = ['id', 'en']
// Every size of text in FF4, which a new person always meets; the other themes at the usual one.
const LOOKS: { style: Style; textScale: number }[] = [
  ...TEXT_SCALES.map((textScale) => ({ style: 'ff4' as const, textScale })),
  ...(['mot', 'dun', 'ddo'] as const).map((style) => ({ style, textScale: 1 })),
]
const ONE_BY_ONE_MS = 60 // between two font files, long enough for the page to be drawn between
const SAME_PLACE_PX = 1 // sub-pixel rounding
// DUN's headline can't be matched (stand-in-fonts.css), and only someone who picked it has it.
const MATCHED_STYLES: Style[] = ['ff4', 'mot', 'ddo']
const ONE_LINE_PX = 32 // the tallest headline line on this screen
const REAL_FONT = '400 15px "Plus Jakarta Sans"' // body text, on every theme's first screen

/** Holds every font file back until the returned function is called, then lets them through one
 * by one, as they come in life: between two of them the words can be a line taller again. */
async function holdFonts(page: Page): Promise<() => void> {
  let letThrough = (): void => {}
  let filesAsked = 0
  const isLetThrough = new Promise<void>((resolve) => (letThrough = resolve))
  await page.route('**/*.woff2', async (route) => {
    const place = filesAsked++
    await isLetThrough
    await new Promise((resolve) => setTimeout(resolve, place * ONE_BY_ONE_MS))
    await route.continue()
  })
  return () => letThrough()
}

async function buttonTops(page: Page): Promise<number[]> {
  const tops: number[] = []
  for (const size of SIZES) {
    await page.setViewportSize(size)
    for (const button of BUTTONS) {
      const box = await page.getByTestId(button).boundingBox()
      if (!box) throw new Error(`${button} is not on the first screen`)
      tops.push(box.y)
    }
  }
  return tops
}

/** Which buttons moved too far, and by how much: "375x812 choose-sign-up -66". */
function movedButtons(before: number[], after: number[]): string[] {
  const places = SIZES.flatMap((size) => BUTTONS.map((button) => `${size.width}x${size.height} ${button}`))
  return places.flatMap((place, index) => {
    const moved = Math.round(after[index]! - before[index]!)
    return Math.abs(moved) > ONE_LINE_PX ? [`${place} ${moved}`] : []
  })
}

interface Look {
  style: Style
  lang: Lang
  size: PhoneSize
  textScale: number
}

/** A new tab on a phone that picked this look, not opened on Yosan yet. */
async function phonePage(browser: Browser, web: string, look: Look): Promise<Page> {
  const context = await phoneContext(browser, web, look.size, look.textScale)
  await context.addInitScript(
    ([pickedLang, pickedStyle]) => {
      window.localStorage.setItem('ava-lang', pickedLang)
      window.localStorage.setItem('ava-style-picked', pickedStyle)
    },
    [look.lang, look.style] as const, // src/lib/preferences.ts
  )
  return context.newPage()
}

/** The first screen's words, with the fonts held back. Not the default "load", which can wait
 * for the fonts. */
async function openOnWords(page: Page): Promise<void> {
  await page.goto('/', { waitUntil: 'domcontentloaded' })
  await expect(page.getByTestId('what-yosan-is')).toBeVisible()
  expect(await page.evaluate((font) => document.fonts.check(font), REAL_FONT)).toBe(false)
}

async function fontsAreIn(page: Page): Promise<void> {
  await page.waitForFunction((font) => document.fonts.check(font) && document.fonts.status === 'loaded', REAL_FONT)
}

declare global {
  interface Window {
    seenTops: Record<string, number[]> // each button's places on screen, while it could be tapped
  }
}

/** Runs in the page: notes where each button is in every frame it can be seen in. */
function noteTops(buttons: string[]): void {
  window.seenTops = Object.fromEntries(buttons.map((button) => [button, []]))
  const look = (): void => {
    for (const button of buttons) {
      const element = document.querySelector(`[data-test=${button}]`)
      if (!element || getComputedStyle(element).visibility === 'hidden') continue
      window.seenTops[button]!.push(element.getBoundingClientRect().top)
    }
    requestAnimationFrame(look)
  }
  requestAnimationFrame(look)
}

/** Waits until every button's place was noted once more, now the fonts are in: a slow machine
 * can be asked for its notes before it has drawn the buttons at all. */
async function lastPlacesNoted(page: Page): Promise<void> {
  const notesBefore = await page.evaluate(() => Object.values(window.seenTops).map((tops) => tops.length))
  await page.waitForFunction(
    (before) => Object.values(window.seenTops).every((tops, index) => tops.length > before[index]!),
    notesBefore,
  )
}

for (const { style, textScale } of LOOKS) {
  for (const lang of TESTED_LANGS) {
    const name = `${style}, ${lang}, text ${Math.round(textScale * 100)}%`
    test(`a button that can be tapped never moves as the fonts arrive: ${name}`, async ({ browser, stack }) => {
      for (const size of SIZES) {
        const page = await phonePage(browser, stack.web, { style, lang, size, textScale })
        await page.addInitScript(noteTops, BUTTONS)
        const letFontsThrough = await holdFonts(page)
        await openOnWords(page)
        await expect(page.getByTestId('choose-sign-in')).toBeHidden()
        letFontsThrough()
        await expect(page.getByTestId('choose-sign-in')).toBeVisible()
        await fontsAreIn(page)
        await lastPlacesNoted(page)
        for (const [button, tops] of Object.entries(await page.evaluate(() => window.seenTops))) {
          const place = `${size.width}x${size.height} ${button}`
          expect(Math.max(...tops) - Math.min(...tops), `${place} moved`).toBeLessThanOrEqual(SAME_PLACE_PX)
        }
        await page.context().close()
      }
    })
  }
}

test('the buttons show and work when the fonts never come', async ({ browser, stack }) => {
  const page = await phonePage(browser, stack.web, { style: 'ff4', lang: 'id', size: SIZES[0]!, textScale: 1 })
  await holdFonts(page)
  await openOnWords(page)
  await page.getByTestId('choose-sign-in').click()
  await expect(page.getByTestId('use-password')).toBeVisible()
  await page.context().close()
})

// For fonts that come after the buttons stopped waiting: the stand-ins keep that to one line.
for (const style of MATCHED_STYLES) {
  for (const lang of TESTED_LANGS) {
    test(`fonts that come late move the buttons by a line at most: ${style}, ${lang}`, async ({ browser, stack }) => {
      const page = await phonePage(browser, stack.web, { style, lang, size: SIZES[0]!, textScale: 1 })
      const letFontsThrough = await holdFonts(page)
      await openOnWords(page)
      const before = await buttonTops(page) // hidden buttons keep their room, so they have a place
      letFontsThrough()
      await fontsAreIn(page)
      expect(movedButtons(before, await buttonTops(page))).toEqual([])
      await page.context().close()
    })
  }
}
