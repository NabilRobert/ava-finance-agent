// The sign-in page's first screen fits the screen with no page scroll, as live: web sign-up
// off and Yosan with a WhatsApp number, so the first screen is Sign in with the email form,
// then "Chat on WhatsApp", then Telegram. Every other journey's stack has sign-up on and so
// opens on the choice: with only those, this screen scrolled by up to 152px on phones and no
// check saw it (bug 162). Measured at every size signInFits.test.ts lists, in id, en and ja,
// in every theme. With Telegram's error showing the way in must stay in view; the page may
// scroll a little then, so that is checked by where the buttons are, not by the scroll.
import type { Page } from '@playwright/test'
import { LANGS, STYLES, type Lang, type Style } from '../../src/lib/preferences'
import { expect, test } from '../support/fixtures'

test.use({ isWebSignUpOn: false })

// The sizes the sign-in screens are measured at (signInFits.test.ts): phones, then desktop
// browser windows from a short 800x600 to a 1440x900 screen's full height.
const SIZES = [
  { width: 375, height: 667 },
  { width: 375, height: 812 },
  { width: 390, height: 844 },
  { width: 800, height: 600 },
  { width: 1280, height: 690 },
  { width: 1280, height: 720 },
  { width: 1440, height: 790 },
  { width: 1470, height: 830 },
  { width: 1512, height: 860 },
  { width: 1440, height: 900 },
]
const PHONE_SIZES = SIZES.filter((size) => size.width < 768) // the `md` breakpoint
const SLACK_PX = 1 // sub-pixel rounding
const TELEGRAM_SCRIPT = 'https://telegram.org/js/telegram-widget.js*'

interface Measured {
  where: string
  scroll: number // how far the page scrolls; 0 when it fits
}

async function openFirstScreen(page: Page, lang: Lang, style: Style): Promise<void> {
  await page.addInitScript(
    ([langKey, styleKey, picked]) => {
      window.localStorage.setItem(langKey, picked[0])
      window.localStorage.setItem(styleKey, picked[1])
    },
    ['ava-lang', 'ava-style-picked', [lang, style]] as const, // src/lib/preferences.ts
  )
  await page.goto('/')
  await expect(page.getByTestId('chat-on-whatsapp')).toBeVisible()
  await expect(page.getByTestId('telegram-sign-in')).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
}

/** The first screen once Telegram's script has loaded, as a person sees it. */
async function openSettled(page: Page, lang: Lang, style: Style): Promise<void> {
  await openFirstScreen(page, lang, style)
  await expect(page.getByTestId('telegram-sign-in')).toBeEnabled()
}

async function pageScroll(page: Page): Promise<number> {
  return page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight)
}

async function topOf(page: Page, testId: string): Promise<number> {
  const box = await page.getByTestId(testId).boundingBox()
  if (!box) throw new Error(`${testId} is not on the first screen`)
  return box.y
}

/** Each size's page scroll, where it scrolls; on the way, the order of the ways is checked. */
async function scrolledSizes(page: Page, lang: Lang, style: Style): Promise<Measured[]> {
  const scrolled: Measured[] = []
  for (const size of SIZES) {
    await page.setViewportSize(size)
    const where = `${lang} ${style} ${size.width}x${size.height}`
    const scroll = await pageScroll(page)
    if (scroll > SLACK_PX) scrolled.push({ where, scroll })
    const order = [await topOf(page, 'email-start'), await topOf(page, 'chat-on-whatsapp')]
    order.push(await topOf(page, 'telegram-sign-in'))
    expect.soft(order, `${where}: email, then WhatsApp, then Telegram`).toEqual([...order].sort((a, b) => a - b))
  }
  return scrolled
}

async function expectInView(page: Page, where: string, testIds: string[]): Promise<void> {
  const height = page.viewportSize()?.height ?? 0
  for (const testId of testIds) {
    const box = await page.getByTestId(testId).boundingBox()
    expect.soft(box && box.y + box.height <= height + SLACK_PX, `${where}: ${testId} in view`).toBe(true)
  }
}

test('the first screen fits every size, language and theme, with WhatsApp above Telegram', async ({ page }) => {
  test.setTimeout(180_000)
  const scrolled: Measured[] = []
  for (const lang of LANGS) {
    for (const style of STYLES) {
      await openSettled(page, lang, style)
      scrolled.push(...(await scrolledSizes(page, lang, style)))
    }
  }
  expect(scrolled).toEqual([])
})

test("with Telegram's error showing, the way in and the error stay in view on a phone", async ({ page }) => {
  await page.route(TELEGRAM_SCRIPT, (route) => route.abort()) // the page says the widget failed
  for (const lang of LANGS) {
    await openFirstScreen(page, lang, 'ff4')
    await expect(page.getByTestId('telegram-problem')).toBeVisible()
    for (const size of PHONE_SIZES) {
      await page.setViewportSize(size)
      const ways = ['email-start', 'chat-on-whatsapp', 'telegram-sign-in', 'telegram-problem']
      await expectInView(page, `${lang} ${size.width}x${size.height}`, ways)
    }
  }
})
