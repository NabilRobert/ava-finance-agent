// The bot's /web link (D30, D77): its code signs in from a signed-out page, and opened while
// someone is signed in it still shows its code page (bug 118), with a warning naming whose
// sign-in it would replace and Keep as the main button (bug 120). Only the switch button
// switches accounts: Enter in the code boxes does nothing while signed in.
import type { Page, Request } from '@playwright/test'
import { test, expect, type Person, type WebLink, type Yosan } from '../support/fixtures'
import { expectSignedInAs, signInByTelegram, typeCode } from '../support/steps'
import { say } from '../support/words'

const LINK_LOGIN = '/api/login/link' // lib/api.ts: loginWithLink

interface OpenedLink {
  signedIn: Person // whose session the page had when the link opened
  owner: Person // whose account the link signs in to
  link: WebLink
}

// A's session, then B's /web link opened in the same tab, as from the bot's chat.
async function openOthersLink(page: Page, yosan: Yosan): Promise<OpenedLink> {
  const signedIn = yosan.newPerson()
  const owner = yosan.newPerson()
  await yosan.telegramAccount(signedIn)
  await yosan.telegramAccount(owner)
  await signInByTelegram(page, yosan, signedIn)
  const link = await yosan.webLinkFor(owner)
  await page.goto(link.path)
  await expect(page.getByTestId('switch-warning')).toBeVisible()
  return { signedIn, owner, link }
}

function isLinkLogin(request: Request): boolean {
  return request.method() === 'POST' && new URL(request.url()).pathname === LINK_LOGIN
}

test.describe('a /web link signed out', () => {
  test('typing its code signs its owner in', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.telegramAccount(person)
    const link = await yosan.webLinkFor(person)
    await page.goto(link.path)
    await expect(page.getByTestId('link-person')).toContainText(person.handle)
    await expect(page.getByTestId('switch-warning')).toHaveCount(0)
    await typeCode(page, link.code, 'signin.codeGroup')
    await expectSignedInAs(page, person)
  })

  // WhatsApp's "sheet" (D120): the page is in the address, and stays there after the code.
  test('a link to the Google Sheet page opens it once the code is typed', async ({ page, yosan }) => {
    const person = yosan.newPerson()
    await yosan.telegramAccount(person)
    const link = await yosan.webLinkFor(person)
    await page.goto(link.path.replace('/#', '/sheet#'))
    await typeCode(page, link.code, 'signin.codeGroup')
    await expect(page.getByTestId('sidebar-person')).toContainText(person.handle)
    await expect(page).toHaveURL(/\/sheet$/) // the token is gone, the page is kept
  })
})

test.describe('a /web link while signed in', () => {
  test('shows its code page with a warning naming both accounts', async ({ page, yosan }) => {
    const { signedIn, owner } = await openOthersLink(page, yosan)
    const warning = say('signin.switchWarning', {
      current: `${signedIn.name} (${signedIn.handle})`, // lib/person.ts: nameWithHandle
      other: `${owner.name} (${owner.handle})`,
    })
    await expect(page.getByTestId('switch-warning')).toHaveText(warning)
    await expect(page.getByTestId('link-person')).toContainText(owner.handle)
    await expect(page.getByTestId('keep-session')).toHaveText(say('signin.keepSession'))
    await expect(page.getByTestId('link-submit')).toHaveText(say('signin.switchButton'))
  })

  test('keep goes back to the app, still signed in as the same account', async ({ page, yosan }) => {
    const { signedIn } = await openOthersLink(page, yosan)
    await page.getByTestId('keep-session').click()
    await expect(page.getByTestId('switch-warning')).toHaveCount(0)
    await expectSignedInAs(page, signedIn)
    expect(new URL(page.url()).hash).toBe('') // the token left the address bar (D30)
    await page.reload()
    await expectSignedInAs(page, signedIn)
  })

  test('enter in the code boxes does not switch; only the switch button does', async ({ page, yosan }) => {
    const { owner, link } = await openOthersLink(page, yosan)
    const linkLogins: Request[] = []
    page.on('request', (request) => {
      if (isLinkLogin(request)) linkLogins.push(request)
    })
    await typeCode(page, link.code, 'signin.codeGroup')
    await page.keyboard.press('Enter')
    // The code page stays, ready to switch: neither the last box nor Enter sent the code.
    await expect(page.getByTestId('switch-warning')).toBeVisible()
    await expect(page.getByTestId('link-submit')).toBeEnabled()
    expect(linkLogins).toHaveLength(0)
    await page.getByTestId('link-submit').click()
    await expectSignedInAs(page, owner)
    expect(linkLogins).toHaveLength(1)
  })
})
