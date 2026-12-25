// Every page fits a phone's screen, with larger text too, and the bottom bar stays put.
// A page wider than the screen makes a phone browser zoom the whole page out, and the fixed
// bar moves with the zoom (the report: Account on a Samsung phone, Samsung Internet, larger
// text). Each page is opened as a person would open it, from the bar or from More, with
// Yosan's answers slowed so the loading state shows. Every frame while it opens, and the page
// once settled, must fit (support/fit.ts). The data is at the widths' limits (support/phone.ts).
import type { Page, TestInfo } from '@playwright/test'
import { test, expect } from '../support/fixtures'
import { lastTap, problemsWhileOpening, settle, startFrames, stopFrames } from '../support/fit'
import {
  LONG,
  PHONE_SIZES,
  TEXT_SCALES,
  fillForWidths,
  phoneContext,
  showLongBusiness,
  showWhatsAppConnected,
  type PhoneSize,
} from '../support/phone'
import { expectHome, openChoice, useTelegram } from '../support/steps'
import { say } from '../support/words'

const PASSWORD = 'Lokal-Coba-2026' // made up for these journeys
const ADMIN_TELEGRAM_ID = 9000 // tests/support/web_harness.py: ADMIN_TELEGRAM_ID
const SLOW_ANSWER_MS = 400 // long enough for a page's loading state to show
const WALK_TIMEOUT_MS = 240_000 // a dozen pages, each with its answers slowed
const PERSON_PAGES = [
  '/',
  '/entries',
  '/add',
  '/ask',
  '/insights',
  '/assets',
  '/sheet',
  '/businesses',
  '/account',
  '/about',
  '/more',
]
const ADMIN_PAGES = ['/admin', '/admin/activity', '/admin/activity/logs', '/admin/reports']
// A business's pages carry its name in the header's switch on a phone.
const BUSINESS_PAGES = ['/', '/entries', '/add', '/ask', '/insights']

// The guard: the narrowest phone at the browser's text size and at the largest, and a common
// iPhone in between. PHONE_FIT_ALL=1 runs every size at every text size.
const GUARDED = [
  { size: PHONE_SIZES[0], textScale: TEXT_SCALES[0] },
  { size: PHONE_SIZES[0], textScale: TEXT_SCALES[2] },
  { size: PHONE_SIZES[2], textScale: TEXT_SCALES[1] },
]
const RUNS =
  process.env.PHONE_FIT_ALL === '1'
    ? PHONE_SIZES.flatMap((size) => TEXT_SCALES.map((textScale) => ({ size, textScale })))
    : GUARDED

async function slowYosanDown(page: Page): Promise<void> {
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

// Opens the page where a person would find its link: on screen, else on More.
async function openFromNavigation(page: Page, path: string): Promise<void> {
  if (await follow(page, path)) return
  if (!page.url().endsWith('/more') && (await follow(page, '/more'))) {
    await settle(page)
    if (await follow(page, path)) return
  }
  await page.goto(path) // not linked on a phone (Logs): opened by its address
}

async function expectFits(page: Page, where: string, testInfo: TestInfo, open: () => Promise<void>): Promise<void> {
  await startFrames(page)
  await open()
  await settle(page)
  const frames = await stopFrames(page)
  const problems = problemsWhileOpening(frames)
  if (problems.length > 0) {
    await testInfo.attach(where, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' })
  }
  expect.soft(problems, `${where} at ${page.viewportSize()?.width}px`).toEqual([])
  await expectLastTapClearOfBar(page, where)
}

// The page's lowest link or button scrolls clear of the bar, and nothing covers it, so a tap
// lands without force (a check made in the page: a button that is briefly disabled while its
// page refreshes still counts).
async function expectLastTapClearOfBar(page: Page, where: string): Promise<void> {
  const last = await lastTap(page)
  if (!last) return
  expect.soft(last.overlap, `${where}: "${last.text}" ends under the bottom bar`).toBeLessThanOrEqual(0)
  expect.soft(last.isOnTop, `${where}: "${last.text}" is covered, so a tap misses it`).toBe(true)
}

async function walk(page: Page, paths: string[], testInfo: TestInfo): Promise<void> {
  for (const path of paths) {
    await expectFits(page, path, testInfo, () => openFromNavigation(page, path))
  }
}

async function signInByPassword(page: Page, email: string): Promise<void> {
  await openChoice(page, 'sign-in')
  await page.getByTestId('use-password').click()
  await page.getByLabel(say('email.field.label')).fill(email)
  await page.getByLabel(say('email.password.label'), { exact: true }).fill(PASSWORD)
  await page.getByTestId('password-sign-in').click()
  await expectHome(page)
}

const label = (size: PhoneSize, textScale: number): string =>
  `${size.width}×${size.height}, text ${Math.round(textScale * 100)}%`

for (const { size, textScale } of RUNS) {
  test.describe(`a phone at ${label(size, textScale)}`, () => {
    test.describe.configure({ timeout: WALK_TIMEOUT_MS })
    test('the sign-in and sign-up screens fit', async ({ browser, stack }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      await expectFits(page, 'first screen', testInfo, () => page.goto('/').then(() => undefined))
      await expectFits(page, 'sign-in choice', testInfo, () => openChoice(page, 'sign-in'))
      await expectFits(page, 'password', testInfo, () => page.getByTestId('use-password').click())
      await page.getByTestId('way-back').click()
      await expectFits(page, 'sign-up choice', testInfo, () => openChoice(page, 'sign-up'))
      await expectFits(page, 'terms', testInfo, () => page.goto('/terms').then(() => undefined))
      await context.close()
    })

    test('every page fits, with the bar still at the foot', async ({ browser, stack, yosan }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      const person = { ...yosan.newPerson(), name: LONG.name }
      const email = LONG.email.replace('@', `.${person.telegramId}@`)
      await yosan.emailAccount({ ...person, email }, PASSWORD)
      await signInByPassword(page, email)
      await fillForWidths(page)
      await showWhatsAppConnected(page)
      await slowYosanDown(page)
      await walk(page, PERSON_PAGES, testInfo)
      await context.close()
    })

    test('the admin pages fit', async ({ browser, stack, yosan }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      const admin = { ...yosan.newPerson(), telegramId: ADMIN_TELEGRAM_ID, name: LONG.name }
      await yosan.telegramAccount(admin)
      await openChoice(page, 'sign-in')
      await useTelegram(page, yosan, admin)
      await expectHome(page)
      await slowYosanDown(page)
      await walk(page, ADMIN_PAGES, testInfo)
      await context.close()
    })

    test("a business's pages fit, with its long name in the header", async ({ browser, stack, yosan }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      const admin = { ...yosan.newPerson(), telegramId: ADMIN_TELEGRAM_ID, name: LONG.name }
      await yosan.telegramAccount(admin)
      await openChoice(page, 'sign-in')
      await useTelegram(page, yosan, admin)
      await expectHome(page)
      await showLongBusiness(page)
      await slowYosanDown(page)
      await walk(page, BUSINESS_PAGES, testInfo)
      // Still the business: a page opened by its address would have dropped back to Personal.
      await expect(page.locator('[data-test=scope-switch]:visible').last()).toContainText(LONG.business.slice(0, 4))
      await context.close()
    })
  })
}
