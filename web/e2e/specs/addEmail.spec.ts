// Adding an email on the Account page (D74, D92): the emailed code saves it, and the email
// then signs in to the same account. And the email handover (D104, bug 112): an address a
// stuck web sign-up holds, added to another account with its code, cancels that sign-up and
// moves there, so signing in by it reaches the account it moved to, not Connect Telegram.
import type { Page } from '@playwright/test'
import { test, expect, type Yosan } from '../support/fixtures'
import {
  createByEmail,
  expectSignedInAs,
  openChoice,
  signInByCode,
  signInByTelegram,
  signOutFromSidebar,
  typeCode,
} from '../support/steps'
import { say } from '../support/words'

async function addEmailOnAccount(page: Page, yosan: Yosan, email: string): Promise<void> {
  await page.getByTestId('sidebar-person').click()
  const emailRow = page.getByTestId('email-row')
  await expect(emailRow).toContainText(say('email.account.noEmail'))
  await emailRow.getByRole('button', { name: say('email.account.addEmail') }).click()
  await page.getByLabel(say('email.account.newEmail')).fill(email)
  await page.getByRole('button', { name: say('email.account.sendCode') }).click()
  await expect(page.getByTestId('email-code')).toBeVisible() // so the code read is this step's
  await typeCode(page, await yosan.codeTo(email))
  await expect(page.getByTestId('sign-in-security').getByRole('status')).toHaveText(say('email.account.emailSaved'))
  await expect(emailRow).toContainText(email)
}

test.describe('adding an email', () => {
  test('a telegram account adds an email by its code, and the email then signs it in', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.telegramAccount(person)
    await signInByTelegram(page, yosan, person)
    await addEmailOnAccount(page, yosan, person.email)
    await signOutFromSidebar(page)
    await openChoice(page, 'sign-in')
    await signInByCode(page, yosan, person.email)
    await expectSignedInAs(page, person)
  })
})

test.describe('the email handover (bug 112)', () => {
  // A newcomer creates an account by email, accepts the agreement, and stops at Connect
  // Telegram: a pending sign-up that holds the address.
  async function leaveSignUpStuck(page: Page, yosan: Yosan, email: string): Promise<void> {
    await createByEmail(page, yosan, { ...yosan.newPerson(), email })
    await page.getByTestId('connect-leave').getByTestId('sign-out').click()
    await expect(page.getByTestId('sign-in-choice')).toBeVisible()
  }

  test('another account adding a stuck sign-up email takes it over', async ({ page, yosan }) => {
    const stuck = yosan.newPerson() // only its email is used: the sign-up never gets a chat
    const existing = yosan.newPerson()
    await yosan.telegramAccount(existing)
    await leaveSignUpStuck(page, yosan, stuck.email)
    // Three codes to one address is the server's limit for 15 minutes, so this journey spends
    // them on the sign-up, the add and the sign-in after, and checks no sign-in in between.
    await signInByTelegram(page, yosan, existing)
    await addEmailOnAccount(page, yosan, stuck.email)
    await signOutFromSidebar(page)
    await openChoice(page, 'sign-in')
    await signInByCode(page, yosan, stuck.email)
    await expectSignedInAs(page, existing)
    await expect(page.getByTestId('connect-telegram')).toHaveCount(0)
  })
})
