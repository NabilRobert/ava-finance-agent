// Paying for Pribadi on the web, end to end (D135, D136): a person gives a contact number (D153)
// and signs up on Paket, sees
// where to pay (part P's made-up account), sends a proof after checking it's the right one,
// and signs out; the admin signs in, finds it in Pembayaran and approves it after "has the
// money arrived?"; the person's Paket then shows the code, and Aktifkan switches Pribadi on.
// Their payment history opens their proof; the plan that now runs is extended after a check,
// and the admin's Semua filters find it. Money sent back leaves the income as it was, and the
// person's bell says so (D146).
// Each page keeps a way back to More on a phone.
import type { Page } from '@playwright/test'
import { test, expect, type Yosan } from '../support/fixtures'
import { PASSWORD, signInAdmin, signInByPassword } from '../support/phoneWalk'
import { phoneContext } from '../support/phone'
import { signOutFromSidebar } from '../support/steps'
import { say } from '../support/words'

// The longest journey: five sign-ins, four sign-outs and a dozen pages. It takes 15-18s on a
// laptop, in WebKit and Chromium alike, and 44s with the CPU 6 times slower, every step growing
// evenly: CI's shared runners went past the default 45s (bug 195).
const PAY_JOURNEY_TIMEOUT_MS = 90_000
const TYPED_CONTACT = '0812-0000-0001' // made up
const CONTACT = '+6281200000001'
const PHONE = { width: 390, height: 844 }
const SMALL_PHONE = { width: 360, height: 640 }
const LARGEST_TEXT = 1.3 // Android's largest usual font size
// The question's yes this far from the screen's foot. A browser moves a field that opens off the screen,
// but not one that opens at its very edge, under the bar.
const QUESTION_HEIGHTS_PX = [90, 130, 170, 210]
const INSIDE_PX = 3 // a tap this far inside the field's lower edge
// The paid days begin once the free month ends, whichever day that is.
const STARTS_LATER = new RegExp(`^${say('plan.history.badges.starts', { date: '' })}\\S`)
const FAKE_NUMBER = '0012003400' // tests/support/payments.py: FAKE_NUMBER, never a real one
// A 1×1 PNG: the smallest photo Ava takes as a proof.
// The one part of GET /api/plan read here (src/lib/plan.ts: PlanSummary, which imports what
// the e2e build doesn't resolve).
interface PlanCheckTime {
  payment_check_working_days: { fewest: number; most: number }
}
const PROOF_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=',
  'base64',
)

// Perpanjang asks for the number the operator may reach them on (D153): the way back keeps the
// length, a bad number says why, and saving a good one makes the request by itself.
async function giveNumberAtPerpanjang(page: Page): Promise<void> {
  const box = page.getByTestId('contact-number-step')
  await page.getByTestId('plan-sign-up-button').click()
  await page.getByTestId('confirm').click()
  await expect(page.getByTestId('contact-number-input')).toBeFocused()
  await page.getByTestId('contact-number-keep').click()
  await expect(page.getByTestId('plan-total')).toBeVisible()
  await page.getByTestId('plan-sign-up-button').click()
  await page.getByTestId('confirm').click()
  await box.getByTestId('contact-number-input').fill('812 0000 0001')
  await box.getByTestId('contact-number-save').click()
  await expect(box.getByTestId('contact-number-problem')).toHaveText(say('plan.contactNumber.problems.no_country'))
  await box.getByTestId('contact-number-input').fill(TYPED_CONTACT)
  await box.getByTestId('contact-number-save').click()
  await expect(page.getByTestId('contact-number-shown')).toHaveText(CONTACT)
}

// The check time is Ava's (catalog.py: PAYMENT_CHECK_WORKING_DAYS), so it is read from the plan
// answer rather than typed here. It is asked apart from the page, with the same signed-in
// session: the page's own answer can be gone from the browser once the page moves on
// ("Network.getResponseBody: No resource with given identifier", once in CI).
async function readCheckDays(page: Page): Promise<PlanCheckTime['payment_check_working_days']> {
  const answer = await page.request.get('/api/plan')
  expect(answer.status()).toBe(200)
  return ((await answer.json()) as PlanCheckTime).payment_check_working_days
}

async function signUpAndSendProof(page: Page): Promise<void> {
  await page.goto('/plan')
  const checkDays = await readCheckDays(page)
  await expect(page.getByTestId('plan-chip')).toHaveText(say('plan.standing.free_month'))
  await expect(page.getByTestId('contact-number-form')).toHaveCount(0) // the prices come first
  await giveNumberAtPerpanjang(page)
  await expect(page.getByTestId('pay-number')).toHaveText(FAKE_NUMBER)
  await page.getByTestId('proof-pick').locator('input[type=file]').setInputFiles({
    name: 'bukti.png',
    mimeType: 'image/png',
    buffer: PROOF_PNG,
  })
  await expect(page.getByTestId('proof-check-question')).toHaveText(say('plan.proof.check.question'))
  await expect(page.getByTestId('proof-check-photo')).toBeVisible() // the slip itself, before it goes
  await page.getByTestId('proof-send').click()
  await expect(page.getByText(say('plan.proofSent.note', { ...checkDays }))).toBeVisible()
  await expect(page.getByTestId('proof-check')).toHaveCount(0) // sent: nothing left to ask (bug 299)
}

async function approveAsAdmin(page: Page, yosan: Yosan, payerName: string): Promise<void> {
  await signOutFromSidebar(page)
  await signInAdmin(page, yosan)
  await page.goto('/admin/payments')
  const card = page.getByTestId('payment-proof_sent').filter({ hasText: payerName })
  await expect(card.getByTestId('payment-proof')).toHaveCount(1)
  await expect(card.getByTestId('payer-number')).toHaveText(CONTACT)
  // The menu counts this proof among those that wait (others' may wait too), and one fewer after.
  const badge = page.getByTestId('badge-payments')
  const waiting = Number(await badge.textContent())
  expect(waiting).toBeGreaterThanOrEqual(1)
  await card.getByTestId('payment-approve').click()
  await expect(card.getByText(say('payments.confirm.approve'))).toBeVisible()
  await card.getByTestId('confirm').click()
  await expect(page.getByText(say('payments.done.approve'))).toBeVisible()
  await expect(badge).toHaveCount(waiting === 1 ? 0 : 1)
  if (waiting > 1) await expect(badge).toHaveText(String(waiting - 1))
  await signOutFromSidebar(page)
}

// The paid person's Riwayat pembayaran opens like a receipt, and their proof opens from it.
async function openOwnProof(page: Page): Promise<void> {
  const payment = page.getByTestId('own-payment')
  await expect(payment.getByTestId('own-payment-badge')).toHaveText(STARTS_LATER) // after the free month
  await payment.getByTestId('own-payment-toggle').click()
  await expect(payment.getByTestId('receipt-code')).toHaveText(/^\d{5}$/)
  const proof = await payment.getByTestId('payment-proof').getAttribute('href')
  const opened = await page.request.get(proof ?? '')
  expect(opened.status()).toBe(200)
  expect(opened.headers()['content-type']).toMatch(/^image\//)
}

// A plan that still runs is extended, not signed up for: Perpanjang asks first, and Batal
// opens nothing.
async function extendByThreeMonths(page: Page): Promise<void> {
  await page.goto('/plan')
  const signUp = page.getByTestId('plan-offers').getByTestId('plan-sign-up')
  await expect(signUp.locator('h3')).toHaveText(say('plan.choose.extend.title'))
  await page.getByTestId('plan-length-3').click()
  await page.getByTestId('plan-sign-up-button').click()
  const question = page.getByTestId('confirm-box')
  await expect(question).toContainText(say('plan.extend.yes'))
  await expect(question.getByTestId('plan-extend-days')).toBeVisible()
  await question.getByRole('button', { name: say('common.cancel') }).click()
  await expect(question).toHaveCount(0)
  await expect(page.getByTestId('pay-number')).toHaveCount(0) // nothing was opened
  await page.getByTestId('plan-sign-up-button').click()
  await question.getByTestId('confirm').click()
  await expect(page.getByTestId('pay-number')).toHaveText(FAKE_NUMBER)
}

async function pick(page: Page, menu: string, option: string): Promise<void> {
  await page.getByRole('button', { name: menu, exact: true }).click()
  await page.getByRole('option', { name: option, exact: true }).click()
}

// Semua's filters reach Ava and combine: a status finds the extension that waits and not the
// paid plan, and a time and chat neither matches find nothing, with a reset that brings both back.
async function filterPembayaran(page: Page, yosan: Yosan, payerName: string): Promise<void> {
  await signOutFromSidebar(page)
  await signInAdmin(page, yosan)
  await page.goto('/admin/payments')
  await page.getByRole('radio', { name: say('payments.views.all') }).click()
  await pick(page, say('payments.filters.status'), say('payments.filters.statuses.waiting_payment'))
  const paid = page.getByTestId('payment-active').filter({ hasText: payerName })
  const extension = page.getByTestId('payment-waiting_payment').filter({ hasText: payerName })
  await expect(extension).toBeVisible()
  await expect(paid).toHaveCount(0)
  await pick(page, say('payments.filters.when'), say('payments.filters.times.ends_month'))
  await pick(page, say('payments.filters.channel'), say('payments.channels.whatsapp'))
  await expect(page.getByText(say('payments.noMatch'))).toBeVisible()
  await page.getByTestId('payments-reset-empty').click()
  await expect(extension).toBeVisible()
  await expect(paid.getByTestId('payment-badge')).toHaveText(STARTS_LATER)
}

// Dikembalikan asks first, naming the payer, and this month's income keeps the payment.
async function sendMoneyBack(page: Page, payerName: string): Promise<void> {
  const income = page.getByTestId('income-this-month')
  const before = await income.innerText()
  const paid = page.getByTestId('payment-active').filter({ hasText: payerName })
  await paid.getByTestId('payment-returned').click()
  await expect(paid.getByTestId('confirm-who')).toContainText(payerName)
  await expect(paid.getByTestId('returned-keeps-plan')).toBeVisible()
  await paid.getByTestId('confirm').click()
  await expect(page.getByText(say('payments.done.returned'))).toBeVisible()
  await expect(paid.getByTestId('payment-returned')).toHaveCount(0) // once
  await expect(income).toHaveText(before, { useInnerText: true })
}

// Each part is a named step, so a journey that runs out of time says where (bug 195).
test('a person pays for Pribadi on the web and the admin approves it', async ({ page, yosan }) => {
  test.setTimeout(PAY_JOURNEY_TIMEOUT_MS)
  const payer = { ...yosan.newPerson(), name: 'Pembayar' }
  await test.step('the person signs up and sends a proof', async () => {
    await yosan.emailAccount(payer, PASSWORD)
    await signInByPassword(page, payer.email)
    await signUpAndSendProof(page)
  })
  await test.step('the admin approves it', () => approveAsAdmin(page, yosan, payer.name))
  await test.step('the person switches Pribadi on', async () => {
    await signInByPassword(page, payer.email)
    await page.goto('/plan')
    // An email payer has no WhatsApp connected, and Telegram takes no code (D140): only Aktifkan.
    await expect(page.getByTestId('plan-step-approved')).toBeVisible()
    await expect(page.getByTestId('plan-code-whatsapp')).toHaveCount(0)
    await page.getByTestId('plan-activate').click()
    await expect(page.getByTestId('plan-chip')).toHaveText(say('plan.standing.active'))
  })
  await test.step('the person opens their own proof', () => openOwnProof(page))
  await test.step('the person extends by three months', () => extendByThreeMonths(page))
  await test.step("the admin's filters find it", () => filterPembayaran(page, yosan, payer.name))
  await test.step('the admin sends the money back', () => sendMoneyBack(page, payer.name))
  await test.step("the person's bell says so", async () => {
    await signOutFromSidebar(page)
    await signInByPassword(page, payer.email)
    await page.locator('[data-test=bell]:visible').click()
    await expect(page.getByTestId('bell-notice').first()).toContainText(say('bell.kinds.payment_returned.title'))
    await page.getByTestId('bell-close').click()
    await page.goto('/plan')
    await expect(page.getByTestId('plan-chip')).toHaveText(say('plan.standing.active')) // still on
  })
})

test('on a phone, Paket and Pembayaran each lead back to More', async ({ page, yosan }) => {
  await page.setViewportSize(PHONE)
  await signInAdmin(page, yosan)
  for (const path of ['/plan', '/admin/payments']) {
    await page.goto(path)
    await expect(page.getByTestId('pay-to').or(page.getByTestId('plan-offers')).first()).toBeVisible()
    await page.getByTestId('back-to-more').click()
    await expect(page).toHaveURL(/\/more$/)
  }
})

// The step is a few screens above Daftar on a phone, so the page has to go there (bug 300).
test('on a phone, signing up leads up to where to pay', async ({ browser, stack, yosan }) => {
  const context = await phoneContext(browser, stack.web, PHONE, 1)
  const page = await context.newPage()
  const person = yosan.newPerson()
  await yosan.emailAccount(person, PASSWORD)
  await signInByPassword(page, person.email)
  await page.goto('/plan')
  await page.getByTestId('plan-sign-up-button').click()
  await page.getByTestId('confirm').click()
  await page.getByTestId('contact-number-input').fill(TYPED_CONTACT)
  await page.getByTestId('contact-number-save').click()
  const heading = page.getByRole('heading', { name: say('plan.waiting.title') })
  await expect(heading).toBeFocused()
  await expect(heading).toBeInViewport()
  await context.close()
})

test('with large text, the number box opens clear of the bottom bar', async ({ browser, stack, yosan }) => {
  const context = await phoneContext(browser, stack.web, SMALL_PHONE, LARGEST_TEXT)
  const page = await context.newPage()
  const person = yosan.newPerson()
  await yosan.emailAccount(person, PASSWORD)
  await signInByPassword(page, person.email)
  // Indonesian: its longer lines push the field furthest down.
  await context.addInitScript(() => window.localStorage.setItem('ava-lang', 'id'))
  await page.goto('/plan')
  for (const height of QUESTION_HEIGHTS_PX) {
    await page.getByTestId('plan-sign-up-button').click()
    // Its yes is the press that opens the number box.
    await page.getByTestId('confirm').evaluate((button, fromFoot) => {
      window.scrollBy(0, button.getBoundingClientRect().bottom - (window.innerHeight - fromFoot))
      if (button instanceof HTMLElement) button.click()
    }, height)
    const field = page.getByTestId('contact-number-input')
    await expect(field).toBeFocused()
    const isOnTop = await field.evaluate((element, inside) => {
      const { left, bottom, width } = element.getBoundingClientRect()
      return document.elementFromPoint(left + width / 2, bottom - inside) === element
    }, INSIDE_PX)
    expect.soft(isOnTop, `the bar covers the field, yes at ${height}px`).toBe(true)
    await page.getByTestId('contact-number-keep').click()
  }
  await context.close()
})
