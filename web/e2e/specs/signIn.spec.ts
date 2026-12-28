// Signing in from the first screen (D107): the choice with what Yosan is, then Sign in by
// an email code, a password or Telegram. Sign in never makes an account, so an email or a
// Telegram no account uses gets "no account yet" and an offer to create one, which then
// opens the account with the proof already given (no second code or login).
import type { Page } from '@playwright/test'
import { test, expect } from '../support/fixtures'
import {
  acceptAgreement,
  expectHome,
  keepSuggestedUsername,
  openChoice,
  signInByCode,
  skipFirstSetup,
  useTelegram,
} from '../support/steps'
import { say } from '../support/words'

const PASSWORD = 'Lokal-Coba-2026' // made up for these journeys

async function signInByPassword(page: Page, email: string): Promise<void> {
  await page.getByTestId('use-password').click()
  await page.getByLabel(say('email.field.label')).fill(email)
  // exact: the field's show-password button is labelled with the word too
  await page.getByLabel(say('email.password.label'), { exact: true }).fill(PASSWORD)
  await page.getByTestId('password-sign-in').click()
}

test.describe('signing in', () => {
  test('the first screen says what Yosan is and offers sign in or create, choosing neither', async ({ page }) => {
    await page.goto('/')
    await expect(page.getByRole('heading', { name: say('email.way.chooseHead') })).toBeVisible()
    await expect(page.getByTestId('what-yosan-is')).toContainText(say('email.way.about.lead'))
    await expect(page.getByTestId('choose-sign-in')).toHaveText(say('email.way.signIn'))
    await expect(page.getByTestId('choose-sign-up')).toHaveText(say('email.way.create'))
    await expect(page.getByTestId('email-start')).toHaveCount(0)
  })

  test('back from a way returns to the choice', async ({ page }) => {
    await openChoice(page, 'sign-in')
    await page.getByTestId('way-back').click()
    await expect(page.getByTestId('sign-in-choice')).toBeVisible()
  })

  test('an email code signs an account in', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.emailAccount(person)
    await openChoice(page, 'sign-in')
    await signInByCode(page, yosan, person.email)
    await expectHome(page)
  })

  test('a password signs an account in', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.emailAccount(person, PASSWORD)
    await openChoice(page, 'sign-in')
    await signInByPassword(page, person.email)
    await expectHome(page)
  })

  test('a wrong password does not sign in', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.emailAccount(person, `${PASSWORD}-not`)
    await openChoice(page, 'sign-in')
    await signInByPassword(page, person.email)
    await expect(page.getByTestId('password-sign-in')).toBeVisible()
    await expect(page.getByRole('navigation', { name: say('shell.pages') })).toHaveCount(0)
  })

  test('telegram signs an account in', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.telegramAccount(person)
    await openChoice(page, 'sign-in')
    await useTelegram(page, yosan, person)
    await expectHome(page)
  })

  // What everyone who used Yosan before paid plans meets once (D139, D144).
  test('an account from before paid plans accepts the new agreement and picks a username, then reaches home', async ({
    page,
    yosan,
  }) => {
    const person = yosan.newPerson()
    await yosan.accountFromBeforePlans(person)
    await openChoice(page, 'sign-in')
    await useTelegram(page, yosan, person)
    await expect(page.getByText(say('agreement.renewed'))).toBeVisible()
    await page.getByTestId('accept').click()
    await keepSuggestedUsername(page)
    await expectHome(page) // the first setup was done long ago
    await page.reload()
    await expectHome(page) // neither is asked again
  })
})

test.describe('signing in with no account', () => {
  test('an unknown email gets no account yet, and create opens one without a second code', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await openChoice(page, 'sign-in')
    await signInByCode(page, yosan, person.email)
    await expect(page.getByTestId('no-account')).toContainText(say('email.way.noAccount', { email: person.email }))
    await page.getByTestId('no-account-create').click()
    // The kept proof opens the account: the newcomer's agreement, then Connect Telegram.
    await acceptAgreement(page)
    await expect(page.getByTestId('connect-telegram')).toBeVisible()
  })

  test('an unknown email can try another address instead', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await openChoice(page, 'sign-in')
    await signInByCode(page, yosan, person.email)
    await page.getByTestId('no-account-other').click()
    await expect(page.getByTestId('email-start')).toBeVisible()
  })

  test('an unknown telegram gets no account yet, and create opens one', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await openChoice(page, 'sign-in')
    await useTelegram(page, yosan, person)
    await expect(page.getByTestId('no-account')).toContainText(say('email.way.noAccountTelegram'))
    await page.getByTestId('no-account-create').click()
    await acceptAgreement(page)
    await keepSuggestedUsername(page)
    await skipFirstSetup(page)
    await expectHome(page)
  })
})
