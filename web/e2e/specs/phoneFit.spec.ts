// Every page fits a phone's screen, with larger text too, and the bottom bar stays put.
// A page wider than the screen makes a phone browser zoom the whole page out, and the fixed
// bar moves with the zoom (the report: Account on a Samsung phone, Samsung Internet, larger
// text). Each page is opened as a person would open it, from the bar or from More, with
// Yosan's answers slowed so the loading state shows. Every frame while it opens, and the page
// once settled, must fit (support/fit.ts), and no text may lie on other text (fitOverlap.ts). The data is at the widths' limits (support/phone.ts).
// The sheets, drawers and menus are opened once, at the narrowest size: phoneFitSheets.spec.ts.
import { test, expect } from '../support/fixtures'
import {
  LONG,
  PHONE_SIZES,
  TEXT_SCALES,
  fillForWidths,
  phoneContext,
  sendReport,
  showLongBusiness,
  showWhatsAppConnected,
  type PhoneSize,
} from '../support/phone'
import { expectFits, openByAddress, signInAdmin, signInLongPerson, slowYosanDown, walk } from '../support/phoneWalk'
import {
  acceptAgreement,
  askForCode,
  connectLinkOn,
  keepSuggestedUsername,
  openChoice,
  skipFirstSetup,
  typeCode,
} from '../support/steps'
import { say } from '../support/words'

const WALK_TIMEOUT_MS = 240_000 // a dozen pages, each with its answers slowed
// Home comes first, opened by its address once the data is in (support/phone.ts: fillForWidths).
const PERSON_PAGES = [
  '/entries',
  '/add',
  '/ask',
  '/insights',
  '/assets',
  '/sheet',
  '/businesses',
  '/plan',
  '/account',
  '/about',
  '/more',
]
const ADMIN_PAGES = ['/admin', '/admin/activity', '/admin/activity/logs', '/admin/reports', '/admin/payments']
// A business's pages carry its name in the header's switch on a phone. Then More, and the
// personal-only pages on it, reached while the business is chosen (Assets drops the choice
// back to Personal, so it comes last).
const BUSINESS_PAGES = ['/', '/entries', '/add', '/ask', '/insights']
const BUSINESS_MORE_PAGES = ['/more', '/sheet', '/assets']
const PUBLIC_PAGES = ['/terms', '/about', '/report'] // open to anyone, by their address

const [NARROW, , COMMON] = PHONE_SIZES
const [DEFAULT_TEXT, LARGER_TEXT, LARGEST_TEXT] = TEXT_SCALES
// The guard: the narrowest phone at the browser's text size and at the largest, and a common
// iPhone in between. PHONE_FIT_ALL=1 runs every size at every text size.
const GUARDED = [
  { size: NARROW, textScale: DEFAULT_TEXT },
  { size: NARROW, textScale: LARGEST_TEXT },
  { size: COMMON, textScale: LARGER_TEXT },
]
const RUNS =
  process.env.PHONE_FIT_ALL === '1'
    ? PHONE_SIZES.flatMap((size) => TEXT_SCALES.map((textScale) => ({ size, textScale })))
    : GUARDED

const label = (size: PhoneSize, textScale: number): string =>
  `${size.width}×${size.height}, text ${Math.round(textScale * 100)}%`

for (const { size, textScale } of RUNS) {
  test.describe(`a phone at ${label(size, textScale)}`, () => {
    test.describe.configure({ timeout: WALK_TIMEOUT_MS })
    test('the sign-in screens and the public pages fit', async ({ browser, stack }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      await expectFits(page, 'first screen', testInfo, openByAddress(page, '/'), 'outside')
      await expectFits(page, 'sign-in choice', testInfo, () => openChoice(page, 'sign-in'), 'outside')
      await expectFits(page, 'password', testInfo, () => page.getByTestId('use-password').click(), 'outside')
      await page.getByTestId('way-back').click()
      await expectFits(page, 'sign-up choice', testInfo, () => openChoice(page, 'sign-up'), 'outside')
      await slowYosanDown(page) // so each public page's loading state shows, as in the walks
      for (const path of PUBLIC_PAGES) {
        await expectFits(page, `${path}, signed out`, testInfo, openByAddress(page, path), 'outside')
      }
      // A new tab: this one keeps the way picked (sign-up), and would open on it.
      const tab = await context.newPage()
      await openChoice(tab, 'sign-in')
      await tab.getByTestId('use-password').click()
      await tab.getByLabel(say('email.field.label')).fill(LONG.email)
      const forgot = () => tab.getByTestId('forgot-password').click()
      await expectFits(tab, 'forgot password, its code', testInfo, forgot, 'outside')
      await context.close()
    })

    test('the sign-up screens fit, from the code to the first setup', async ({ browser, stack, yosan }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      const newcomer = yosan.newPerson()
      const person = { ...newcomer, email: LONG.email.replace('@', `.${newcomer.telegramId}@`) }
      await openChoice(page, 'sign-up')
      await expectFits(page, 'sign-up code', testInfo, () => askForCode(page, person.email), 'outside')
      const code = await yosan.codeTo(person.email)
      await expectFits(page, 'agreement', testInfo, () => typeCode(page, code), 'outside')
      await expectFits(page, 'connect telegram', testInfo, () => acceptAgreement(page), 'outside')
      // The link opens Telegram in a new tab: kept on this page, so the run calls no one outside.
      const openTelegram = () =>
        page.getByTestId('open-telegram').evaluate((link: HTMLElement) => {
          link.addEventListener('click', (event) => event.preventDefault(), { once: true })
          link.click()
        })
      await expectFits(page, 'waiting for telegram', testInfo, openTelegram, 'outside')
      const connect = async () => {
        await yosan.connectInBot(await connectLinkOn(page), person)
        await expect(page.getByTestId('connect-done')).toBeVisible()
      }
      await expectFits(page, 'connected', testInfo, connect, 'outside')
      const continueOn = () => page.getByRole('button', { name: say('email.connect.continue') }).click()
      await expectFits(page, 'username', testInfo, continueOn, 'outside')
      await expectFits(page, 'first setup', testInfo, () => keepSuggestedUsername(page), 'outside')
      await skipFirstSetup(page)
      await context.close()
    })

    test('every page fits, with the bar still at the foot', async ({ browser, stack, yosan }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      await signInLongPerson(page, yosan)
      // Before the first entry Home is another page (HomeEmpty.vue), whose steps are wordier.
      await expectFits(page, '/, with no entries', testInfo, openByAddress(page, '/'), 'app')
      await fillForWidths(page)
      await showWhatsAppConnected(page)
      await slowYosanDown(page)
      await expectFits(page, '/, with data', testInfo, openByAddress(page, '/'), 'app')
      // The header's big number, picked on its switch: each has its own heading and share line.
      for (const figure of ['spending', 'income']) {
        const pick = () => page.locator(`[data-test=card-${figure}]:visible`).click()
        await expectFits(page, `/, showing ${figure}`, testInfo, pick, 'app')
      }
      // The circle's own switch in its heading, then Show all under it, with a category hidden.
      const circle = page.getByTestId('home-categories')
      const pickIncome = () => circle.getByRole('radio', { name: say('common.in'), exact: true }).click()
      await expectFits(page, '/, income by category', testInfo, pickIncome, 'app')
      const hideOne = () => circle.getByRole('button', { name: LONG.incomeCategory }).click()
      await expectFits(page, '/, an income category hidden', testInfo, hideOne, 'app')
      await walk(page, PERSON_PAGES, testInfo)
      await context.close()
    })

    test('the admin pages fit, and a filter menu near the edge', async ({ browser, stack, yosan }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      await signInAdmin(page, yosan)
      await sendReport(page)
      await slowYosanDown(page)
      await walk(page, ADMIN_PAGES, testInfo)
      await page.goto('/admin/reports')
      const writeOwn = async () => {
        const card = page.getByTestId('report-card').first()
        await card.getByLabel(say('reports.writeOwn')).check()
        await card.getByTestId('report-reason-field').fill(LONG.email.repeat(4))
      }
      await expectFits(page, 'a report, own reply', testInfo, writeOwn, 'app')
      // A filter menu opens leftwards when its chip sits near the right edge (at 360 wide with
      // the browser's text size, the category chip does), rather than off the screen.
      await page.goto('/admin/activity/logs')
      const categoryChip = page.getByRole('button', { name: say('common.category') })
      await expectFits(page, 'logs, category menu', testInfo, () => categoryChip.click(), 'overlay')
      await context.close()
    })

    test("a business's pages fit, with its long name in the header", async ({ browser, stack, yosan }, testInfo) => {
      const context = await phoneContext(browser, stack.web, size, textScale)
      const page = await context.newPage()
      await signInAdmin(page, yosan)
      await showLongBusiness(page)
      await slowYosanDown(page)
      await walk(page, BUSINESS_PAGES, testInfo)
      // Still the business: a page opened by its address would have dropped back to Personal.
      await expect(page.locator('[data-test=scope-switch]:visible').last()).toContainText(LONG.business.slice(0, 4))
      await walk(page, BUSINESS_MORE_PAGES, testInfo)
      await context.close()
    })
  })
}
