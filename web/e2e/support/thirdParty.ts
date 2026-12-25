// Stand-ins for the two scripts the page loads from other sites, so a journey never leaves
// this machine: Telegram's login widget (telegram.org) and Cloudflare Turnstile
// (challenges.cloudflare.com). Both are served at their real addresses through Playwright's
// routing, so the page's CSP and loaders run as in production; only the script differs.
// - Telegram: `auth` answers with the login armed by `armTelegramLogin` (fixtures.ts), the
//   data the stack signed as Telegram would, or false (the popup closed) when none is armed.
// - Turnstile: every widget passes at once, as Cloudflare's always-pass test key does; the
//   stack's server check passes too (stack.py), so CI makes no call to Cloudflare.
import type { BrowserContext } from '@playwright/test'

const TELEGRAM_SCRIPT = 'https://telegram.org/js/telegram-widget.js*'
const TURNSTILE_SCRIPT = 'https://challenges.cloudflare.com/**'
export const ARMED_LOGIN = '__e2eTelegramLogin' // the window property `auth` reads

const TELEGRAM_STAND_IN = `window.Telegram = { Login: { auth: (_options, done) => {
  const login = window.${ARMED_LOGIN} ?? false
  window.${ARMED_LOGIN} = undefined
  done(login)
} } }`

const TURNSTILE_STAND_IN = `window.turnstile = {
  render: (_element, options) => { setTimeout(() => options.callback('e2e-turnstile-token'), 0); return 'e2e-widget' },
  reset: () => undefined,
  remove: () => undefined,
}`

export async function standInForThirdParties(context: BrowserContext): Promise<void> {
  await context.route(TELEGRAM_SCRIPT, (route) =>
    route.fulfill({ contentType: 'text/javascript', body: TELEGRAM_STAND_IN }),
  )
  await context.route(TURNSTILE_SCRIPT, (route) =>
    route.fulfill({ contentType: 'text/javascript', body: TURNSTILE_STAND_IN }),
  )
}
