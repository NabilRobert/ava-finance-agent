// How the phone fit journeys (specs/phoneFit*.spec.ts) open screens and judge them: each is
// opened as a person opens it, while support/fit.ts records every frame, then judged once
// settled. A failure attaches a full-page screenshot, and the walk goes on to the next screen.
import type { Page, TestInfo } from '@playwright/test'
import { expect, type Person, type Yosan } from './fixtures'
import { problemsWhileOpening, readFoot, settle, startFrames, stopFrames } from './fit'
import { readOverlaidText } from './fitOverlap'
import { LONG } from './phone'
import { expectHome, openChoice, useTelegram } from './steps'
import { say } from './words'

export const PASSWORD = 'Lokal-Coba-2026' // made up for these journeys
const ADMIN_TELEGRAM_ID = 9000 // tests/support/web_harness.py: ADMIN_TELEGRAM_ID
const SLOW_ANSWER_MS = 400 // long enough for a page's loading state to show

/** Where a screen sits. `app`: a signed-in page at a phone's width, with the bottom bar and
 * a foot that must scroll clear of it. `overlay`: a sheet, drawer or menu over such a page.
 * `outside`: the sign-in and sign-up screens and the public pages, with no bar. */
export type Place = 'app' | 'overlay' | 'outside'

export async function slowYosanDown(page: Page): Promise<void> {
  await page.route('**/api/**', async (route) => {
    await new Promise((done) => setTimeout(done, SLOW_ANSWER_MS))
    await route.continue()
  })
}

// Follows a link as the router sees a tap. A DOM click, because Playwright's own waits until
// nothing covers the link, and a link low on More sits under the fixed bar until scrolled.
async function follow(page: Page, path: string): Promise<boolean> {
  const link = page.locator(`a[href="${path}"]:visible`).first()
  if ((await link.count()) === 0) return false
  await link.evaluate((element: HTMLElement) => element.click())
  await page.waitForURL((url) => url.pathname === path)
  return true
}

/** Opens the page where a person would find its link: on screen, else on More. */
export async function openFromNavigation(page: Page, path: string): Promise<void> {
  if (await follow(page, path)) return
  if (!page.url().endsWith('/more') && (await follow(page, '/more'))) {
    await settle(page)
    if (await follow(page, path)) return
  }
  await page.goto(path) // not linked on a phone (Logs): opened by its address
}

/** Opens by its address, as a link from outside the app (an email, a bookmark) does. */
export const openByAddress =
  (page: Page, path: string): (() => Promise<void>) =>
  async () => {
    await page.goto(path)
  }

// The page scrolled to its end: its last block ends above the bar (the raised Ask button's
// top), and its lowest link or button does too, with nothing covering it, so a tap lands
// without force (judged in the page: a button briefly disabled while its page refreshes
// still counts).
async function expectFootClearOfBar(page: Page, where: string, testInfo: TestInfo): Promise<void> {
  const { under, roomShort, tap } = await readFoot(page)
  expect.soft(roomShort, `${where}: the page's bottom padding is ${roomShort}px short of the bar`).toBe(0)
  const isTapHidden = tap !== null && (tap.overlap > 0 || !tap.isOnTop)
  if (under || isTapHidden) {
    const body = await page.screenshot() // as it was judged: scrolled to the end, or to the tap
    await testInfo.attach(`${where}, foot`, { body, contentType: 'image/png' })
  }
  expect.soft(under, `${where}: ${under}`).toBeNull()
  if (!tap) return
  expect.soft(tap.overlap, `${where}: "${tap.text}" ends under the bottom bar`).toBeLessThanOrEqual(0)
  expect.soft(tap.isOnTop, `${where}: "${tap.text}" is covered, so a tap misses it`).toBe(true)
}

/** Opens a screen with `open` and checks every frame while it opens, and the settled page. */
export async function expectFits(
  page: Page,
  where: string,
  testInfo: TestInfo,
  open: () => Promise<void>,
  place: Place,
): Promise<void> {
  await startFrames(page)
  await open()
  await settle(page)
  const problems = problemsWhileOpening(await stopFrames(page), place === 'app')
  // Under a sheet or a menu the page's own text is covered on purpose.
  if (place !== 'overlay') problems.push(...(await readOverlaidText(page)))
  if (problems.length > 0) {
    await testInfo.attach(where, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' })
  }
  expect.soft(problems, `${where} at ${page.viewportSize()?.width}px`).toEqual([])
  if (place === 'app') await expectFootClearOfBar(page, where, testInfo)
}

export async function walk(page: Page, paths: string[], testInfo: TestInfo): Promise<void> {
  for (const path of paths) {
    await expectFits(page, path, testInfo, () => openFromNavigation(page, path), 'app')
  }
}

export async function signInByPassword(page: Page, email: string): Promise<void> {
  await openChoice(page, 'sign-in')
  await page.getByTestId('use-password').click()
  await page.getByLabel(say('email.field.label')).fill(email)
  await page.getByLabel(say('email.password.label'), { exact: true }).fill(PASSWORD)
  await page.getByTestId('password-sign-in').click()
  await expectHome(page)
}

/** A person with the longest name and email, signed in by password. */
export async function signInLongPerson(page: Page, yosan: Yosan): Promise<Person> {
  const person = { ...yosan.newPerson(), name: LONG.name }
  const email = LONG.email.replace('@', `.${person.telegramId}@`)
  await yosan.emailAccount({ ...person, email }, PASSWORD)
  await signInByPassword(page, email)
  return { ...person, email }
}

/** The admin (who sees the admin pages), with the longest name, signed in by Telegram. */
export async function signInAdmin(page: Page, yosan: Yosan): Promise<void> {
  const admin = { ...yosan.newPerson(), telegramId: ADMIN_TELEGRAM_ID, name: LONG.name }
  await yosan.telegramAccount(admin)
  await openChoice(page, 'sign-in')
  await useTelegram(page, yosan, admin)
  await expectHome(page)
}
