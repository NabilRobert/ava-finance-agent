// The journeys' `test`: one stack per worker (stack.ts), the page served from it in English
// with the third-party scripts stood in (thirdParty.ts), and `yosan`, the stack's outbox
// and bot side (outbox.py) that a journey uses to play the person's inbox and Telegram.
// Every journey makes its own people (`newPerson`), so journeys sharing a worker's database
// never see each other's accounts. A spec may `test.use({ isWebSignUpOn: false })` for a
// stack as live; Playwright gives it a worker, and so a stack, of its own.
import { test as base, expect, type Page } from '@playwright/test'
import { LATEST } from '../../src/lib/whatsNew'
import { startStack, type StackUrls } from './stack'
import { ARMED_LOGIN, standInForThirdParties } from './thirdParty'

const LANG_KEY = 'ava-lang' // src/lib/preferences.ts
const SEEN_RELEASE_KEY = 'ava-seen-release' // src/lib/preferences.ts
// The name the stack's Telegram gives everyone (tests/support/web_harness.py: signed_login),
// with the username `tester<id>` that tells them apart.
const TELEGRAM_NAME = 'Tester'
const FIRST_TEST_TELEGRAM_ID = 7_000_000

export interface Person {
  telegramId: number
  email: string
  name: string // the first name the page shows: the stack's "Tester" unless a journey picks one
  handle: string // the @username the page shows beside it
}

export interface Connected {
  claim_status: number
  confirm_status: number | null // null: the claim was refused, so the bot never asked
  status: string | null // "connected" or "declined" once confirmed
}

export interface WebLink {
  path: string // "/#signin=<token>", as the bot's /web link opens the page
  code: string
}

export interface Yosan {
  /** Fresh made-up identities: no account holds them until a journey makes one. */
  newPerson: () => Person
  /** An approved, set-up account signed up through Telegram, with a Yosan username. */
  telegramAccount: (person: Person) => Promise<void>
  /** The same from before paid plans: owes the newest agreement, and has no username yet. */
  accountFromBeforePlans: (person: Person) => Promise<void>
  /** The same, with a verified email and, if given, a password. */
  emailAccount: (person: Person, password?: string) => Promise<void>
  /** The last code the fake sender kept for the address. */
  codeTo: (email: string) => Promise<string>
  /** The next Telegram login popup on this page answers as this person. */
  armTelegramLogin: (page: Page, person: Person) => Promise<void>
  /** The bot opening a Connect link (the page's t.me link) as this person. */
  connectInBot: (link: string, person: Person, approve?: boolean) => Promise<Connected>
  /** The bot's /web: a one-time sign-in link and its code. */
  webLinkFor: (person: Person) => Promise<WebLink>
}

let nextTelegramId = FIRST_TEST_TELEGRAM_ID + Math.floor(Math.random() * 1_000_000)

async function call<Answer>(stack: StackUrls, path: string, body?: object): Promise<Answer> {
  const response = await fetch(`${stack.outbox}${path}`, {
    method: body ? 'POST' : 'GET',
    headers: { 'content-type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!response.ok) throw new Error(`outbox ${path} answered ${response.status}: ${await response.text()}`)
  return (await response.json()) as Answer
}

function yosanOn(stack: StackUrls): Yosan {
  return {
    newPerson: () => {
      nextTelegramId += 1
      return {
        telegramId: nextTelegramId,
        email: `e2e-${nextTelegramId}@example.com`,
        name: TELEGRAM_NAME,
        handle: `@tester${nextTelegramId}`,
      }
    },
    telegramAccount: async (person) => {
      await call(stack, '/people/telegram', { telegram_id: person.telegramId, name: person.name })
    },
    accountFromBeforePlans: async (person) => {
      await call(stack, '/people/telegram', { telegram_id: person.telegramId, is_from_before_plans: true })
    },
    emailAccount: async (person, password) => {
      await call(stack, '/people/email', {
        telegram_id: person.telegramId,
        email: person.email,
        password,
        name: person.name,
      })
    },
    codeTo: async (email) => {
      const answer = await call<{ code: string }>(stack, `/code?to=${encodeURIComponent(email)}`)
      return answer.code
    },
    armTelegramLogin: async (page, person) => {
      const login = await call<object>(stack, '/telegram-login', { telegram_id: person.telegramId })
      await page.evaluate(([key, data]) => Reflect.set(window, key, data), [ARMED_LOGIN, login] as const)
    },
    connectInBot: (link, person, approve = true) =>
      call<Connected>(stack, '/bot/connect', { link, telegram_id: person.telegramId, approve }),
    webLinkFor: (person) => call<WebLink>(stack, '/bot/web-link', { telegram_id: person.telegramId }),
  }
}

export const test = base.extend<{ yosan: Yosan }, { stack: StackUrls; isWebSignUpOn: boolean }>({
  isWebSignUpOn: [true, { scope: 'worker', option: true }],
  stack: [
    async ({ isWebSignUpOn }, use) => {
      const running = await startStack(isWebSignUpOn)
      await use(running.urls)
      await running.stop()
    },
    { scope: 'worker', timeout: 120_000 },
  ],
  baseURL: async ({ stack }, use) => use(stack.web),
  context: async ({ context }, use) => {
    await standInForThirdParties(context)
    // English unless the journey picks another language; a saved pick is kept. "What's new"
    // is marked seen, or a browser's first visit opens it over the page (lib/whatsNew.ts).
    await context.addInitScript(
      ([langKey, seenKey, latest]) => {
        if (!window.localStorage.getItem(langKey)) window.localStorage.setItem(langKey, 'en')
        window.localStorage.setItem(seenKey, latest)
      },
      [LANG_KEY, SEEN_RELEASE_KEY, LATEST.id] as const,
    )
    await use(context)
  },
  yosan: async ({ stack }, use) => use(yosanOn(stack)),
})

export { expect }
