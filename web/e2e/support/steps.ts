// The steps the journeys share, as a person takes them on the page: the first screen's
// choice, an email code, Telegram's button, the agreement, the username, the first setup and Home.
// Each waits for what a person would wait for (the code page, an enabled button) before
// it acts, so a spec reads as the journey and never sleeps.
import type { Page } from '@playwright/test'
import { expect, type Person, type Yosan } from './fixtures'
import { say } from './words'

export type FirstChoice = 'sign-in' | 'sign-up' // SignInChoice.vue's two buttons

export async function openChoice(page: Page, way: FirstChoice): Promise<void> {
  await page.goto('/')
  await page.getByTestId(`choose-${way}`).click()
}

// The code page is the proof the send finished, so the fake sender has the code by then.
export async function askForCode(page: Page, email: string): Promise<void> {
  await page.getByLabel(say('email.field.label')).fill(email)
  await page.getByTestId('send-code').click() // waits for Turnstile's stand-in to pass
  await expect(page.getByTestId('code-form')).toBeVisible()
}

// Typed key by key into the first box, as a person does: each digit moves on to the next
// box, and the last one sends the code without a click on Continue.
// `groupLabel`: the boxes' label, the email code's unless it is a /web link's.
export async function typeCode(page: Page, code: string, groupLabel = 'email.code.group'): Promise<void> {
  const boxes = page.getByRole('group', { name: say(groupLabel, { length: code.length }) })
  await boxes.getByRole('textbox').first().click()
  await page.keyboard.type(code)
}

export async function signInByCode(page: Page, yosan: Yosan, email: string): Promise<void> {
  await askForCode(page, email)
  await typeCode(page, await yosan.codeTo(email))
}

export async function useTelegram(page: Page, yosan: Yosan, person: Person): Promise<void> {
  const telegram = page.getByTestId('telegram-sign-in')
  await expect(telegram).toBeEnabled() // Telegram's (stood-in) script has loaded
  await yosan.armTelegramLogin(page, person)
  await telegram.click()
}

export async function acceptAgreement(page: Page): Promise<void> {
  await expect(page.getByText(say('agreement.intro'))).toBeVisible() // the newcomer's words
  await page.getByTestId('accept').click()
}

// The box comes filled with a free suggestion, so one tap does it (D144).
export async function keepSuggestedUsername(page: Page): Promise<void> {
  await expect(page.getByTestId('username')).toBeVisible()
  await page.getByTestId('username-save').click() // waits for the suggestion to load
}

export async function skipFirstSetup(page: Page): Promise<void> {
  await expect(page.getByTestId('setup')).toBeVisible()
  await page.getByTestId('setup-later').click()
}

// Home is open when the pages' navigation marks its Home link as the current page.
export async function expectHome(page: Page): Promise<void> {
  const pages = page.getByRole('navigation', { name: say('shell.pages') })
  await expect(pages.getByRole('link', { name: say('nav.home') })).toHaveAttribute('aria-current', 'page')
}

// The sidebar's person card is the app's "who is this" on a desktop screen (SideNav.vue).
export async function expectSignedInAs(page: Page, person: Person): Promise<void> {
  await expectHome(page)
  await expect(page.getByTestId('sidebar-person')).toContainText(person.handle)
}

export async function signInByTelegram(page: Page, yosan: Yosan, person: Person): Promise<void> {
  await openChoice(page, 'sign-in')
  await useTelegram(page, yosan, person)
  await expectSignedInAs(page, person)
}

export async function signOutFromSidebar(page: Page): Promise<void> {
  await page.getByTestId('sidebar-sign-out').click()
  await expect(page.getByTestId('sign-in-choice')).toBeVisible()
}

// The link the bot is opened with, read from the page as a person's tap would follow it.
export async function connectLinkOn(page: Page): Promise<string> {
  const openTelegram = page.getByTestId('open-telegram')
  await expect(openTelegram).toHaveAttribute('href', /start=connect_/)
  const link = await openTelegram.getAttribute('href')
  if (link === null) throw new Error('Connect Telegram shows no link to open the bot with')
  return link
}

/** A newcomer's web sign-up by email, up to Connect Telegram (pending, no chat yet). */
export async function createByEmail(page: Page, yosan: Yosan, person: Person): Promise<void> {
  await openChoice(page, 'sign-up')
  await signInByCode(page, yosan, person.email)
  await acceptAgreement(page)
  await expect(page.getByTestId('connect-telegram')).toBeVisible()
}
