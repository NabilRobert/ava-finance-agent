// The sheets, drawers and confirm boxes fit a phone too: each opened once, over a page full of
// data at the widths' limits, at the narrowest phone with the largest text (the size where they
// spill first), and measured as the pages are (support/phoneWalk.ts: expectFits). The pages
// themselves, and Logs' filter menu (near the screen's edge only at some sizes), are walked
// at every guarded size in phoneFit.spec.ts.
import type { Page } from '@playwright/test'
import { expect, test } from '../support/fixtures'
import { LONG, PHONE_SIZES, TEXT_SCALES, fillForWidths, phoneContext } from '../support/phone'
import { expectFits, signInAdmin } from '../support/phoneWalk'
import { settle } from '../support/fit'
import { say } from '../support/words'

const SHEETS_TIMEOUT_MS = 180_000
const [NARROW] = PHONE_SIZES
const LARGEST_TEXT = TEXT_SCALES[TEXT_SCALES.length - 1]
const RECEIPT_ID = 'e2e-stand-in-receipt'
// A tall receipt photo, wider than the screen, as a phone camera takes it.
const RECEIPT_PICTURE =
  '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1800"><rect width="1200" height="1800" fill="#eee"/></svg>'

interface ListedEntry {
  entry_id: string
  transaction_name: string
  receipts?: object[]
}

// The list shows a receipt on the long entry and the receipt reads as a picture, so the viewer
// opens without an upload (the stack refuses uploads when the disk is nearly full).
async function standInForReceipt(page: Page): Promise<void> {
  await page.route(
    (url) => url.pathname === '/api/entries',
    async (route) => {
      const answer = await route.fetch()
      const list = (await answer.json()) as { entries: ListedEntry[] } // the app's own EntryList
      const entry = list.entries.find((listed) => listed.transaction_name === LONG.entryName)
      const receipt = { attachment_id: RECEIPT_ID, media_type: 'image/webp', size_bytes: 2_345_678 }
      if (entry) entry.receipts = [{ ...receipt, entry_id: entry.entry_id, created_at: new Date().toISOString() }]
      await route.fulfill({ response: answer, json: list })
    },
  )
  await page.route(`**/api/attachments/${RECEIPT_ID}*`, (route) =>
    route.fulfill({ contentType: 'image/svg+xml', body: RECEIPT_PICTURE }),
  )
}

// A plan that runs, from someone with the longest name, so Dikembalikan's check says all it can.
async function standInForPayment(page: Page): Promise<void> {
  const request = {
    request_id: 'e2e-stand-in-payment',
    plan: 'pribadi',
    months: 12,
    amount_minor: 480_000,
    currency: 'IDR',
    state: 'active',
    created_at: '2027-01-09T08:00:00Z',
    reject_reason: null,
    code: null,
    starts_by: '2027-01-12',
    first_day: '2027-01-12',
    active_until: '2028-01-11',
    returned_at: null,
    proofs_left: 0,
  }
  const item = {
    request,
    tag: '3f2a6c',
    yosan_username: null,
    display_name: LONG.name,
    telegram_username: 'contoh_nama_yang_panjang_sekali',
    contact_number: '+447700900123', // made up: the UK keeps these for stories
    channel: 'telegram',
    plan_now: 'pribadi',
    proofs: [],
    ends_on_if_approved: null,
    standing: 'active',
  }
  await page.route(
    (url) => url.pathname === '/api/admin/payments',
    (route) => route.fulfill({ json: { items: [item], next: null, pay_to: null } }),
  )
}

async function openPage(page: Page, path: string): Promise<void> {
  await page.goto(path)
  await settle(page)
}

const visible = (page: Page, testId: string) => page.locator(`[data-test=${testId}]:visible`).first()

test.describe(`a phone at ${NARROW.width}×${NARROW.height}, text ${Math.round(LARGEST_TEXT * 100)}%`, () => {
  test.describe.configure({ timeout: SHEETS_TIMEOUT_MS })
  test('the sheets, drawers and confirm boxes fit', async ({ browser, stack, yosan }, testInfo) => {
    const context = await phoneContext(browser, stack.web, NARROW, LARGEST_TEXT)
    const page = await context.newPage()
    await signInAdmin(page, yosan)
    await fillForWidths(page)
    await standInForReceipt(page)
    const fits = (where: string, open: () => Promise<void>) => expectFits(page, where, testInfo, open, 'overlay')

    await openPage(page, '/entries')
    const entryName = say('edit.open', { name: LONG.entryName })
    await fits('entry drawer', () => page.getByRole('button', { name: entryName }).first().click())
    await fits('entry drawer, delete confirm', () => page.getByTestId('delete-entry').click())
    await openPage(page, '/entries')
    await fits('category sheet', () => visible(page, 'category-cell').click())
    await openPage(page, '/entries')
    await fits('receipt viewer', () => visible(page, 'view-receipt').click())

    await openPage(page, '/assets')
    await fits('add a holding', () => visible(page, 'add-holding').click())

    await standInForPayment(page)
    await openPage(page, '/admin/payments')
    await fits('Dikembalikan, confirm', () => page.getByTestId('payment-returned').click())

    await openPage(page, '/account')
    await fits('sign out everywhere, confirm', () => page.getByTestId('sign-out-all').click())
    await openPage(page, '/account')
    await fits('new category', () => visible(page, 'new-category').click())
    await openPage(page, '/account')
    const emailRow = page.getByTestId('email-row')
    await fits('add an email', () => emailRow.getByRole('button', { name: say('email.account.addEmail') }).click())
    await page.getByLabel(say('email.account.newEmail')).fill(LONG.email.replace('@', '.admin@'))
    const sendCode = async () => {
      await page.getByRole('button', { name: say('email.account.sendCode') }).click()
      await expect(page.getByTestId('email-code')).toBeVisible()
    }
    await fits('add an email, its code', sendCode) // the long address has no space to wrap at

    await context.close()
  })
})
