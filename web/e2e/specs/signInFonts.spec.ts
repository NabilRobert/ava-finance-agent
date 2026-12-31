// The first sign-in screen's buttons stay where they are when the fonts arrive (bug 294). On a
// slow connection the words show first in the stand-in fonts (src/stand-in-fonts.css); when
// those took more room than the real ones, every button jumped up by up to 66px, and a finger
// on "Create an account" lifted over "Chat on WhatsApp". So the font files are held back, the
// buttons measured, the fonts let through, and the buttons measured again.
import type { Page } from '@playwright/test'
import type { Lang, Style } from '../../src/lib/preferences'
import { expect, test } from '../support/fixtures'
import { PHONE_SIZES, phoneContext } from '../support/phone'

const SIZES = [...PHONE_SIZES, { width: 412, height: 915 }] // the larger Android phones
const BUTTONS = ['choose-sign-in', 'choose-sign-up', 'chat-on-whatsapp']
// Not DUN: its headline can't be matched (stand-in-fonts.css), and only someone who picked it
// on the Account page has it. A new person always meets FF4.
const MATCHED_STYLES: Style[] = ['ff4', 'mot', 'ddo']
const TESTED_LANGS: Lang[] = ['id', 'en']
const IN_PLACE_PX = 3
const ONE_LINE_PX = 32 // the tallest headline line on this screen
// The stand-in is sized on Arial, which iPhones, Macs and Windows have. CI's Linux draws it in
// Liberation Sans, a hair different, so a sentence that just fits one line can take two there.
const MOST_MOVED_PX = process.platform === 'linux' ? ONE_LINE_PX : IN_PLACE_PX
const REAL_FONT = '400 15px "Plus Jakarta Sans"' // body text, on every theme's first screen

/** Holds every font file back until the returned function is called. */
async function holdFonts(page: Page): Promise<() => void> {
  let letThrough = (): void => {}
  const isLetThrough = new Promise<void>((resolve) => (letThrough = resolve))
  await page.route('**/*.woff2', async (route) => {
    await isLetThrough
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
    return Math.abs(moved) > MOST_MOVED_PX ? [`${place} ${moved}`] : []
  })
}

for (const style of MATCHED_STYLES) {
  for (const lang of TESTED_LANGS) {
    test(`the buttons stay put when the fonts arrive: ${style}, ${lang}`, async ({ browser, stack }) => {
      const context = await phoneContext(browser, stack.web, SIZES[0]!, 1)
      await context.addInitScript(
        ([pickedLang, pickedStyle]) => {
          window.localStorage.setItem('ava-lang', pickedLang)
          window.localStorage.setItem('ava-style-picked', pickedStyle)
        },
        [lang, style] as const, // src/lib/preferences.ts
      )
      const page = await context.newPage()
      const letFontsThrough = await holdFonts(page)
      // Not the default "load", which can wait for the fonts held back here.
      await page.goto('/', { waitUntil: 'domcontentloaded' })
      await expect(page.getByTestId('chat-on-whatsapp')).toBeVisible()
      const before = await buttonTops(page)
      expect(await page.evaluate((font) => document.fonts.check(font), REAL_FONT)).toBe(false)

      letFontsThrough()
      await page.waitForFunction((font) => document.fonts.check(font) && document.fonts.status === 'loaded', REAL_FONT)
      expect(movedButtons(before, await buttonTops(page))).toEqual([])
      await context.close()
    })
  }
}
