// Connect Telegram, the page an email sign-up waits on until a chat is linked: its way out
// (Sign out keeps the sign-up, Cancel ends it and frees the email; bug 111), the folded
// panel for a device without Telegram (bug 113), moving on by itself once the bot connects
// (bug 121), and the bot's Not me.
import type { Page } from '@playwright/test'
import { expect, test, type Person, type Yosan } from '../support/fixtures'
import { connectLinkOn, createByEmail, signInByCode } from '../support/steps'
import { say } from '../support/words'

const TELEGRAM_WEB = 'https://web.telegram.org/a/' // ConnectElsewhere.vue's TELEGRAM_WEB

async function openConnectTelegram(page: Page, yosan: Yosan): Promise<Person> {
  const person = yosan.newPerson()
  await createByEmail(page, yosan, person)
  return person
}

async function cancelSignUp(page: Page): Promise<void> {
  await page.getByTestId('cancel-signup').click()
  await page.getByTestId('confirm-box').getByTestId('confirm').click()
  await expect(page.getByTestId('sign-in-choice')).toBeVisible()
}

test.describe('Connect Telegram', () => {
  test('sign out keeps the sign-up, so signing in again with the email returns to Connect Telegram', async ({
    page,
    yosan,
  }) => {
    const person = await openConnectTelegram(page, yosan)

    await page.getByTestId('sign-out').click()
    await expect(page.getByTestId('sign-in-choice')).toBeVisible()

    await page.getByTestId('choose-sign-in').click()
    await signInByCode(page, yosan, person.email)
    await expect(page.getByTestId('connect-telegram')).toBeVisible()
  })

  test('cancel sign-up asks first, and dismissing the question stays on Connect Telegram', async ({ page, yosan }) => {
    await openConnectTelegram(page, yosan)

    await page.getByTestId('cancel-signup').click()
    const question = page.getByRole('alertdialog', { name: say('email.connect.leave.cancelConfirm') })
    await expect(question).toBeVisible()
    await question.getByRole('button', { name: say('common.cancel'), exact: true }).click()

    await expect(question).toBeHidden()
    await expect(page.getByTestId('connect-telegram')).toBeVisible()
    await expect(page.getByTestId('cancel-signup')).toBeVisible()
  })

  test('a cancelled sign-up frees the email at once, so Create with it reaches Connect Telegram again', async ({
    page,
    yosan,
  }) => {
    const person = await openConnectTelegram(page, yosan)

    await cancelSignUp(page)

    await createByEmail(page, yosan, person)
    await expect(page.getByTestId('cancel-signup')).toBeVisible()
  })

  test('after a cancelled sign-up, Sign in with the email finds no account', async ({ page, yosan }) => {
    const person = await openConnectTelegram(page, yosan)

    await cancelSignUp(page)

    await page.getByTestId('choose-sign-in').click()
    await signInByCode(page, yosan, person.email)
    await expect(page.getByTestId('no-account')).toContainText(say('email.way.noAccount', { email: person.email }))
    await expect(page.getByTestId('connect-telegram')).toBeHidden()
  })

  test('the ways for a device without Telegram are folded until opened, then all carry the link', async ({
    page,
    yosan,
  }) => {
    await openConnectTelegram(page, yosan)
    const link = new URL(await connectLinkOn(page))
    const start = link.searchParams.get('start') ?? ''
    const toggle = page.getByRole('button', { name: say('email.connect.elsewhere.toggle') })
    const panel = page.getByTestId('elsewhere-panel')
    await expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await expect(panel).toBeHidden()

    await toggle.click()

    await expect(toggle).toHaveAttribute('aria-expanded', 'true')
    await expect(panel.getByRole('img', { name: say('email.connect.elsewhere.qrLabel') })).toBeVisible()
    await expect(panel.getByRole('button', { name: say('email.connect.elsewhere.copyLink') })).toBeVisible()
    // Telegram Web A reads the whole tg:// address, encoded, from after `#?tgaddr=`.
    const address = `tg://resolve?domain=${link.pathname.slice(1)}&start=${start}`
    await expect(panel.getByRole('link', { name: say('email.connect.elsewhere.openWeb') })).toHaveAttribute(
      'href',
      `${TELEGRAM_WEB}#?tgaddr=${encodeURIComponent(address)}`,
    )
    expect(start).toMatch(/^connect_/)
    await expect(panel.getByTestId('start-message')).toHaveText(`/start ${start}`)
  })

  test('connecting with the message sent by hand moves the page on by itself, with no click', async ({
    page,
    yosan,
  }) => {
    const person = await openConnectTelegram(page, yosan)
    await page.getByTestId('elsewhere-toggle').click()
    const byHand = await page.getByTestId('start-message').textContent()

    const answer = await yosan.connectInBot(byHand ?? '', person)

    expect(answer.status).toBe('connected')
    await expect(page.getByTestId('connect-done')).toBeVisible()
    await expect(page.getByRole('heading', { name: say('email.connect.doneHead') })).toBeVisible()
    await expect(page.getByTestId('connect-telegram')).toBeHidden()
  })

  test('Not me in the bot leaves the page on Connect Telegram', async ({ page, yosan }) => {
    const person = await openConnectTelegram(page, yosan)

    const answer = await yosan.connectInBot(await connectLinkOn(page), person, false)
    expect(answer.status).toBe('declined')
    // The page hears only /api/me, so let it ask once after the No before judging.
    await page.waitForResponse((response) => response.url().endsWith('/api/me'))

    await expect(page.getByTestId('connect-telegram')).toBeVisible()
    await expect(page.getByTestId('open-telegram')).toBeVisible()
    await expect(page.getByTestId('connect-done')).toBeHidden()
  })

  test('after Not me, a fresh link from a reload still connects', async ({ page, yosan }) => {
    const person = await openConnectTelegram(page, yosan)
    const refusedLink = await connectLinkOn(page)
    const refused = await yosan.connectInBot(refusedLink, person, false)
    expect(refused.status).toBe('declined')

    await page.reload()
    await expect(page.getByTestId('open-telegram')).toBeVisible()
    await expect(page.getByTestId('open-telegram')).not.toHaveAttribute('href', refusedLink)
    const answer = await yosan.connectInBot(await connectLinkOn(page), person)

    expect(answer.status).toBe('connected')
    await expect(page.getByTestId('connect-done')).toBeVisible()
  })
})
