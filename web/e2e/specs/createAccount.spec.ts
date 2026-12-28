// Creating an account on the web, from the Sign in / Create choice (D107): by email (the code,
// the agreement, Connect Telegram in the bot, a username, the first setup, Home) and by
// Telegram (the agreement, a username, the first setup, Home); Create with an email or a Telegram that already has an
// account, which signs into it; and declining the agreement, which keeps nothing.
import { expect, test } from '../support/fixtures'
import {
  acceptAgreement,
  askForCode,
  connectLinkOn,
  createByEmail,
  expectHome,
  keepSuggestedUsername,
  openChoice,
  skipFirstSetup,
  typeCode,
  useTelegram,
} from '../support/steps'
import { say } from '../support/words'

test.describe('creating an account', () => {
  test('creating an account by email reaches connect telegram, and connecting in the bot moves on without a click', async ({
    page,
    yosan,
  }) => {
    const person = yosan.newPerson()
    await createByEmail(page, yosan, person)

    const connected = await yosan.connectInBot(await connectLinkOn(page), person)
    expect(connected.status).toBe('connected')
    // Nothing on the page was clicked since the link showed: the page's own check finds it (bug 121).
    await expect(page.getByTestId('connect-done')).toBeVisible()
    await expect(page.getByText(say('email.connect.doneBody'))).toBeVisible()

    await page.getByRole('button', { name: say('email.connect.continue') }).click()
    await keepSuggestedUsername(page)
    await skipFirstSetup(page)
    await expectHome(page)
  })

  test('creating an account with telegram goes through the agreement, a username and the first setup to home', async ({
    page,
    yosan,
  }) => {
    const person = yosan.newPerson()
    await openChoice(page, 'sign-up')
    await expect(page.getByTestId('telegram-sign-in')).toHaveText(say('email.way.createTelegram'))
    await useTelegram(page, yosan, person)
    await acceptAgreement(page)
    // Open sign-up lets a Telegram newcomer in on accepting (D78), so no Connect step and no wait.
    await keepSuggestedUsername(page)
    await skipFirstSetup(page)
    await expectHome(page)
  })

  test('creating an account with an email that already has one signs into that account', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.emailAccount(person)
    await openChoice(page, 'sign-up')
    await askForCode(page, person.email)
    await typeCode(page, await yosan.codeTo(person.email))
    // The code proves the inbox, and the inbox is on an approved, set-up account: no second one.
    await expectHome(page)
  })

  test('creating an account with a telegram that already has one signs into that account', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.telegramAccount(person)
    await openChoice(page, 'sign-up')
    await useTelegram(page, yosan, person)
    await expectHome(page)
  })

  test('declining the agreement while creating by email keeps nothing and goes back to the choice', async ({
    page,
    yosan,
  }) => {
    const person = yosan.newPerson()
    await openChoice(page, 'sign-up')
    await askForCode(page, person.email)
    await typeCode(page, await yosan.codeTo(person.email))
    await expect(page.getByTestId('agreement-text')).toBeVisible()
    await page.getByTestId('decline').click()

    await expect(page.getByText(say('agreement.declinedNewcomer'))).toBeVisible()
    await page.getByRole('button', { name: say('agreement.backToSignIn') }).click()
    await expect(page.getByTestId('sign-in-choice')).toBeVisible()

    // Signing in with the same inbox finds no account: declining opened none.
    await page.getByTestId('choose-sign-in').click()
    await askForCode(page, person.email)
    await typeCode(page, await yosan.codeTo(person.email))
    await expect(page.getByTestId('no-account')).toBeVisible()
  })
})
