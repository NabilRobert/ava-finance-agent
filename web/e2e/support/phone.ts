// A phone for the fit journey (specs/phoneFit.spec.ts): its screen sizes, larger text as
// Samsung Internet and Android's font size give it, data that stresses widths, and the two
// measures the journey checks. The page must be no wider than the screen; if it is, a
// phone browser zooms the whole page out to fit it, and the fixed bottom bar moves with
// the zoom. The bar must sit at the screen's foot, as wide as the screen.
import { expect, type Browser, type BrowserContext, type Page } from '@playwright/test'
import { LATEST } from '../../src/lib/whatsNew'
import { installFitMeasures, settle, watchRequests } from './fit'
import { enlargeInlineText, enlargeSheetText } from './textSize'
import { standInForThirdParties } from './thirdParty'

export interface PhoneSize {
  width: number
  height: number
}

// The narrowest common Android (360×640), then the iPhones most people hold.
export const PHONE_SIZES: PhoneSize[] = [
  { width: 360, height: 640 },
  { width: 375, height: 812 },
  { width: 390, height: 844 },
]
// 1: the browser's default. 1.15 and 1.3: Samsung Internet's larger text, or Android's font size.
export const TEXT_SCALES = [1, 1.15, 1.3]
const PHONE_STEP_TIMEOUT_MS = 15_000 // no step waits forever: a stuck one fails and says where

// Synthetic values at the app's limits: 40 characters for a kind or a category name
// (MAX_KIND_NAME_CHARS), one with no space to break at, and an amount near the entry cap.
export const LONG = {
  name: 'Kusumawardhani Prameswari Wicaksono',
  email: 'kusumawardhani.prameswari.wicaksono@example.com',
  kinds: ['Reksa Dana Pasar Uang Syariah Mandiri X', 'DanaDaruratKeluargaBesarTahunDuaRibuXX'],
  owedKind: 'Cicilan Rumah Subsidi Bank Tabungan Neg',
  category: 'Langganan Aplikasi Streaming Keluargaku',
  // In title case, as Yosan keeps a category's name.
  incomeCategory: 'Hasil Sewa Kontrakan Keluarga Di Bekasi',
  entryName: 'Bayar cicilan rumah subsidi bulan Desember',
  amount: 987_654_321, // Rp 987.654.321, under the Rp 1.000.000.000 entry cap
  business: 'Toko Kelontong Sumber Rejeki Abadi Nusantara Jaya',
}

/** A phone of this size: touch, the phone's zoom-to-fit, larger text if asked, in English
 * with "what's new" already seen, and the third-party scripts stood in. */
export async function phoneContext(
  browser: Browser,
  baseURL: string,
  size: PhoneSize,
  textScale: number,
): Promise<BrowserContext> {
  // isMobile gives the phone's meta viewport and zoom-to-fit, in Chromium and WebKit; Playwright
  // doesn't support it in Firefox, whose viewport still checks the page against the screen.
  const isMobile = browser.browserType().name() !== 'firefox'
  const context = await browser.newContext({ viewport: size, isMobile, hasTouch: true, baseURL })
  context.setDefaultTimeout(PHONE_STEP_TIMEOUT_MS)
  context.on('page', watchRequests)
  await standInForThirdParties(context)
  await context.addInitScript((latest) => {
    window.localStorage.setItem('ava-lang', 'en')
    window.localStorage.setItem('ava-seen-release', latest)
  }, LATEST.id)
  await installFitMeasures(context)
  if (textScale !== 1) {
    await context.addInitScript(enlargeSheetText, textScale)
    await context.addInitScript(enlargeInlineText, textScale)
  }
  return context
}

// Runs in the page, through the app's own API, with the session's CSRF token.
async function seedThroughPage(arg: typeof LONG): Promise<void> {
  const me = (await (await fetch('/api/me')).json()) as { csrf_token: string }
  const headers = { 'content-type': 'application/json', 'X-CSRF-Token': me.csrf_token }
  const send = async (path: string, body: object): Promise<{ draft_id?: string; status?: string }> => {
    const answer = await fetch(path, { method: 'POST', headers, body: JSON.stringify(body) })
    if (!answer.ok) throw new Error(`${path} answered ${answer.status}: ${await answer.text()}`)
    return (await answer.json()) as { draft_id?: string; status?: string }
  }
  const notice = (await (await fetch('/api/assets/notice?language=en')).json()) as { version: number }
  await send('/api/assets', { is_on: true, notice_version: notice.version })
  const kinds = (await (await fetch('/api/assets/kinds')).json()) as { colours: string[]; icons: string[] }
  const look = { colour: kinds.colours[0], icon: kinds.icons[0] }
  for (const name of arg.kinds) await send('/api/assets/kinds', { name, side: 'owned', ...look })
  await send('/api/assets/kinds', { name: arg.owedKind, side: 'owed', ...look })
  await send('/api/categories', { name: arg.category, direction: 'spending', ...look })
  await send('/api/assets/holdings', {
    side: 'owned',
    kind: 'cash',
    name: arg.entryName,
    unit: 'IDR',
    amount_minor: arg.amount,
  })
  const today = new Date().toISOString().slice(0, 10)
  await send('/api/categories', { name: arg.incomeCategory, direction: 'income', ...look })
  const save = async (direction: string, category: string): Promise<void> => {
    const entry = { transaction_name: arg.entryName, amount_minor: arg.amount, direction, occurred_on: today }
    const draft = await send('/api/entries/drafts/form', entry)
    const saved = await send(`/api/entries/drafts/${draft.draft_id}/confirm`, { category })
    if (saved.status !== 'saved') throw new Error(`the ${direction} entry wasn't saved: ${saved.status}`)
  }
  await save('spending', arg.category)
  await save('income', arg.incomeCategory)
}

/** The signed-in person's widest data: assets on, long kinds and a category at the name
 * limit, a holding, and an entry of Rp 987.654.321 each way. Made through the page's own API calls. */
export async function fillForWidths(page: Page): Promise<void> {
  await page.evaluate(seedThroughPage, LONG)
}

/** WhatsApp shows as connected on Account, as the only way in (D118): the widest row, with
 * its longer note and Open chat beside Change number. Only the read is answered here. */
export async function showWhatsAppConnected(page: Page): Promise<void> {
  await page.route('**/api/whatsapp', async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const connectedAt = new Date().toISOString()
    const chat = { is_on: true, chat_link: 'https://wa.me/6280000000000' } // stack.py's made-up number
    return route.fulfill({ json: { ...chat, connected_at: connectedAt, is_only_way_in: true, is_only_chat: true } })
  })
}

/** A report in the inbox from the page's own person, as the form sends one. */
export async function sendReport(page: Page): Promise<void> {
  await page.evaluate(async () => {
    const me = (await (await fetch('/api/me')).json()) as { csrf_token: string }
    await fetch('/api/reports', {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'X-CSRF-Token': me.csrf_token },
      body: JSON.stringify({ kind: 'bug', text: 'The summary chart is blank', page: '/insights' }),
    })
  })
}

/** The admin's business, with a long name, made through the page's API (an admin's is
 * approved as it is made), then chosen in the header's switch so every page shows it. The
 * choice isn't kept over a reload, so later pages must open from the bar or More. */
export async function showLongBusiness(page: Page): Promise<void> {
  await page.evaluate(async (name) => {
    const me = (await (await fetch('/api/me')).json()) as { csrf_token: string }
    const mine = (await (await fetch('/api/businesses')).json()) as { businesses: unknown[] }
    if (mine.businesses.length > 0) return
    await fetch('/api/businesses', {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'X-CSRF-Token': me.csrf_token },
      body: JSON.stringify({ name }),
    })
  }, LONG.business)
  await page.goto('/')
  await settle(page)
  // A tap while Home is still drawing can land on a switch that is then replaced, so the
  // sheet never opens: tap again until it shows.
  await expect(async () => {
    await page.locator('[data-test=scope-switch]:visible').last().click()
    await expect(page.getByRole('dialog')).toBeVisible({ timeout: 2_000 })
  }).toPass({ timeout: PHONE_STEP_TIMEOUT_MS })
  await page.getByRole('dialog').getByRole('button', { name: LONG.business }).click()
}
