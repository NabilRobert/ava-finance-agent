// A phone for the fit journey (specs/phoneFit.spec.ts): its screen sizes, larger text as
// Samsung Internet and Android's font size give it, data that stresses widths, and the two
// measures the journey checks. The page must be no wider than the screen; if it is, a
// phone browser zooms the whole page out to fit it, and the fixed bottom bar moves with
// the zoom. The bar must sit at the screen's foot, as wide as the screen.
import { expect, type Browser, type BrowserContext, type Page } from '@playwright/test'
import { LATEST } from '../../src/lib/whatsNew'
import { installFrameFinders, installFrameReader, settle, watchRequests } from './fit'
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
  entryName: 'Bayar cicilan rumah subsidi bulan Desember',
  amount: 987_654_321, // Rp 987.654.321, under the Rp 1.000.000.000 entry cap
  business: 'Toko Kelontong Sumber Rejeki Abadi Nusantara Jaya',
}

/** Every px font size in the page's stylesheets, and the root size that rem and em follow,
 * grows by `factor`, as a browser's text size setting does; boxes in px stay as they are. */
function enlargeText(factor: number): void {
  const scaled = new WeakSet<CSSStyleSheet>()
  const scaleRules = (rules: CSSRuleList): void => {
    for (const rule of Array.from(rules)) {
      const px = rule instanceof CSSStyleRule ? /^([\d.]+)px$/.exec(rule.style.fontSize) : null
      if (px && rule instanceof CSSStyleRule) rule.style.fontSize = `${Number(px[1]) * factor}px`
      if ('cssRules' in rule) scaleRules((rule as CSSGroupingRule).cssRules)
    }
  }
  const scaleSheets = (): void => {
    document.documentElement.style.fontSize = `${100 * factor}%`
    for (const sheet of Array.from(document.styleSheets)) {
      if (scaled.has(sheet)) continue
      scaled.add(sheet)
      scaleRules(sheet.cssRules)
    }
  }
  // A page's stylesheet can arrive later (a lazy page's CSS), so new ones are scaled too.
  new MutationObserver(scaleSheets).observe(document, { childList: true, subtree: true })
  document.addEventListener('load', scaleSheets, true)
}

/** A phone of this size: touch, the phone's zoom-to-fit (Chromium), larger text if asked, in
 * English with "what's new" already seen, and the third-party scripts stood in. */
export async function phoneContext(
  browser: Browser,
  baseURL: string,
  size: PhoneSize,
  textScale: number,
): Promise<BrowserContext> {
  const isChromium = browser.browserType().name() === 'chromium'
  // WebKit has no isMobile mode; its viewport still checks the page against the screen.
  const context = await browser.newContext({ viewport: size, isMobile: isChromium, hasTouch: true, baseURL })
  context.setDefaultTimeout(PHONE_STEP_TIMEOUT_MS)
  context.on('page', watchRequests)
  await standInForThirdParties(context)
  await context.addInitScript((latest) => {
    window.localStorage.setItem('ava-lang', 'en')
    window.localStorage.setItem('ava-seen-release', latest)
  }, LATEST.id)
  await context.addInitScript(installFrameFinders)
  await context.addInitScript(installFrameReader)
  if (textScale !== 1) await context.addInitScript(enlargeText, textScale)
  return context
}

async function seedThroughPage(): Promise<void> {
  // Runs in the page, through the app's own API, with the session's CSRF token.
  const arg = (window as unknown as { __fill: typeof LONG }).__fill
  const me = (await (await fetch('/api/me')).json()) as { csrf_token: string }
  const headers = { 'content-type': 'application/json', 'X-CSRF-Token': me.csrf_token }
  const send = async (path: string, body: object): Promise<{ draft_id?: string }> => {
    const answer = await fetch(path, { method: 'POST', headers, body: JSON.stringify(body) })
    if (!answer.ok) throw new Error(`${path} answered ${answer.status}: ${await answer.text()}`)
    return (await answer.json()) as { draft_id?: string }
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
  const draft = await send('/api/entries/drafts/form', {
    transaction_name: arg.entryName,
    amount_minor: arg.amount,
    direction: 'spending',
    occurred_on: today,
  })
  await send(`/api/entries/drafts/${draft.draft_id}/confirm`, { category: arg.category })
}

/** The signed-in person's widest data: assets on, long kinds and a category at the name
 * limit, a holding and an entry of Rp 987.654.321. Made through the page's own API calls. */
export async function fillForWidths(page: Page): Promise<void> {
  await page.evaluate((fill) => Reflect.set(window, '__fill', fill), LONG)
  await page.evaluate(seedThroughPage)
}

/** WhatsApp shows as connected on Account: the row the report came from. Only the read is
 * answered here; Yosan's number is set on the stack (stack.py), so the row shows. */
export async function showWhatsAppConnected(page: Page): Promise<void> {
  await page.route('**/api/whatsapp', async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    return route.fulfill({ json: { is_on: true, connected_at: new Date().toISOString() } })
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
