// The choice before signing in (SignInChoice, SignInWays): with email sign-in and web sign-up
// both on, the page asks first whether to sign in or create an account, since leading into
// sign-up made a person with an account open a second one by mistake. Sign in never creates
// an account, by email or by Telegram. Each way has a way out (Back, the other way), the way is
// kept for the tab, and without sign-up the page is the plain sign-in it was.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import SignIn from '@/components/signin/SignIn.vue'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import { keptCodeStep } from '@/lib/codeStep'
import * as email from '@/lib/emailSignin'
import type { TelegramLoginUser } from '@/lib/telegram'
import emailEn from '@/i18n/en/email'
import emailId from '@/i18n/id/email'
import emailJa from '@/i18n/ja/email'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  login: vi.fn(),
  signUpWithProvenTelegram: vi.fn(),
}))
vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  askEmailCode: vi.fn(),
  loginWithEmailCode: vi.fn(),
}))

const RINA = 'rina@example.com'
const SENT = { status: 'sent', minutes: 5, code_digits: 6 }
const SIGNED_IN = { status: 'approved', csrf_token: 'csrf' }
const TELEGRAM_USER: TelegramLoginUser = { id: 7, first_name: 'Rina', auth_date: 1, hash: 'signed' }
const NO_ACCOUNT = new ApiError(email.NO_ACCOUNT_STATUS, 'no Yosan account uses this Telegram', {
  reason: email.NO_ACCOUNT_REASON,
})
const GONE = new ApiError(410, 'that code is used or expired')

interface PageOptions {
  emailSiteKey?: string | null
  isSignUpOn?: boolean
}

beforeEach(() => {
  vi.clearAllMocks()
  window.turnstile = {
    render: (_element, given) => {
      given.callback('token') // Cloudflare's always-pass test key
      return 'widget'
    },
    reset: () => undefined,
    remove: () => undefined,
  }
  // Telegram's popup, answered at once by a person who signs in.
  window.Telegram = { Login: { auth: (_options, callback) => callback(TELEGRAM_USER) } }
  vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
})
afterEach(() => {
  delete window.turnstile
  delete window.Telegram
})

async function openSignIn({ emailSiteKey = 'site-key', isSignUpOn = true }: PageOptions = {}): Promise<VueWrapper> {
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const page = mount(SignIn, {
    props: { botId: '42', botUsername: 'ava_bot', emailSiteKey, isSignUpOn },
    global: { plugins: [router] },
  })
  await flushPromises()
  return page
}

async function click(page: VueWrapper, test: string): Promise<void> {
  await page.get(`[data-test=${test}]`).trigger('click')
  await flushPromises()
}

async function askForCode(page: VueWrapper): Promise<void> {
  await page.get('input[type=email]').setValue(RINA)
  await page.get('[data-test=email-start]').trigger('submit')
  await flushPromises()
}

const isChoice = (page: VueWrapper): boolean => page.find('[data-test=sign-in-choice]').exists()
const has = (page: VueWrapper, test: string): boolean => page.find(`[data-test=${test}]`).exists()

describe('the choice before signing in', () => {
  it('says Yosan starts free, which holds before and after plans start', async () => {
    const page = await openSignIn()
    expect(page.text()).toContain('Start free')
    expect(page.text()).not.toContain('during the test')
  })

  it('shows two equal buttons and nothing chosen', async () => {
    const page = await openSignIn()
    const signIn = page.get('[data-test=choose-sign-in]')
    const create = page.get('[data-test=choose-sign-up]')
    expect(signIn.classes()).toEqual(create.classes())
    expect(signIn.classes()).toEqual(expect.arrayContaining(['btn', 'btn-primary']))
    expect([signIn.text(), create.text()]).toEqual(['Sign in', 'Create an account'])
    expect(has(page, 'email-start')).toBe(false)
    expect(has(page, 'telegram-sign-in')).toBe(false)
  })

  // A first look found the choice too empty: a few lines say what Yosan is.
  it('says what Yosan is above the two buttons', async () => {
    const page = await openSignIn()
    const about = page.get('[data-test=what-yosan-is]')
    expect(about.text()).toContain('Yosan is a money notebook you fill in by chat.')
    expect(about.findAll('li').map((point) => point.text())).toEqual([
      'Note spending and income by chat, on Telegram or the web',
      'See where your money goes, and ask about it any time',
      'Your data stays yours: delete it any time',
    ])
    const html = page.html()
    expect(html.indexOf('what-yosan-is')).toBeLessThan(html.indexOf('choose-sign-in'))
  })

  // The About page names Telegram and the web; WhatsApp waits until it is live.
  it.each([
    ['id', emailId],
    ['en', emailEn],
    ['ja', emailJa],
  ])('claims no WhatsApp in %s, which Yosan does not offer yet', (_lang, messages) => {
    expect(Object.values(messages.email.way.about).join(' ')).not.toMatch(/whatsapp/i)
  })

  it('says it only on the choice, not once a way is picked', async () => {
    const page = await openSignIn()
    await click(page, 'choose-sign-in')
    expect(has(page, 'what-yosan-is')).toBe(false)
  })

  it('opens Sign in with the email form and its password way', async () => {
    const page = await openSignIn()
    await click(page, 'choose-sign-in')
    expect(has(page, 'email-start')).toBe(true)
    expect(has(page, 'use-password')).toBe(true)
    expect(has(page, 'bot-help')).toBe(true)
  })

  it('opens Create with a code only: no password way and no /web steps', async () => {
    const page = await openSignIn()
    await click(page, 'choose-sign-up')
    expect(has(page, 'email-start')).toBe(true)
    expect(has(page, 'use-password')).toBe(false)
    expect(has(page, 'bot-steps')).toBe(false)
    expect(page.get('[data-test=telegram-sign-in]').text()).toBe('Start with Telegram')
  })

  it.each(['choose-sign-in', 'choose-sign-up'])('goes back to the choice from %s', async (choice) => {
    const page = await openSignIn()
    await click(page, choice)
    expect(isChoice(page)).toBe(false)
    await click(page, 'way-back')
    expect(isChoice(page)).toBe(true)
  })

  it('switches to Sign in from "Already have an account?"', async () => {
    const page = await openSignIn()
    await click(page, 'choose-sign-up')
    await click(page, 'have-account')
    expect(has(page, 'use-password')).toBe(true)
  })

  it('switches to Create from "New to Yosan?"', async () => {
    const page = await openSignIn()
    await click(page, 'choose-sign-in')
    await click(page, 'to-sign-up')
    expect(has(page, 'email-start')).toBe(true)
    expect(has(page, 'use-password')).toBe(false)
  })
})

describe('the sign-in page with nothing to choose', () => {
  it('shows the email form at once while sign-up is off, with no Back', async () => {
    const page = await openSignIn({ isSignUpOn: false })
    expect(isChoice(page)).toBe(false)
    expect(has(page, 'use-password')).toBe(true)
    expect(has(page, 'way-switch')).toBe(false)
  })

  it('shows Telegram only while email is off', async () => {
    const page = await openSignIn({ emailSiteKey: null })
    expect(isChoice(page)).toBe(false)
    expect(has(page, 'email-start')).toBe(false)
    expect(page.get('[data-test=telegram-sign-in]').classes()).toContain('btn-primary')
    expect(has(page, 'way-switch')).toBe(false)
  })
})

describe('the way, kept for the tab', () => {
  it('is the same after the page is left and opened again', async () => {
    const first = await openSignIn()
    await click(first, 'choose-sign-up')
    first.unmount()
    const again = await openSignIn()
    expect(isChoice(again)).toBe(false)
    expect(has(again, 'use-password')).toBe(false)
  })

  it("keeps a Create code step's isSignUp, and sends it with the code", async () => {
    vi.mocked(email.loginWithEmailCode).mockResolvedValue(SIGNED_IN)
    const first = await openSignIn()
    await click(first, 'choose-sign-up')
    await askForCode(first)
    first.unmount()
    expect(keptCodeStep()?.isSignUp).toBe(true)
    const again = await openSignIn()
    const boxes = again.findAll('[role=group] input')
    for (const [index, digit] of [...'482931'].entries()) await boxes[index]?.setValue(digit)
    await flushPromises()
    expect(email.loginWithEmailCode).toHaveBeenCalledWith(RINA, '482931', 'en', true)
  })

  it('reads a code step kept without isSignUp as a sign-in', () => {
    const older = { email: RINA, sent: { minutes: 5, code_digits: 6 }, isReset: false, sentAt: Date.now() }
    sessionStorage.setItem('yosan-code-step', JSON.stringify(older))
    expect(keptCodeStep()?.isSignUp).toBe(false)
  })

  it("goes back to the Create way's form on changing the address", async () => {
    const page = await openSignIn()
    await click(page, 'choose-sign-up')
    await askForCode(page)
    await page
      .findAll('button')
      .find((button) => button.text() === 'Change email')
      ?.trigger('click')
    await flushPromises()
    expect(has(page, 'email-start')).toBe(true)
    expect(has(page, 'have-account')).toBe(true)
  })
})

describe('Telegram on each way', () => {
  async function telegramOnSignIn(): Promise<VueWrapper> {
    vi.mocked(api.login).mockRejectedValue(NO_ACCOUNT)
    const page = await openSignIn()
    await click(page, 'choose-sign-in')
    await click(page, 'telegram-sign-in')
    return page
  }

  it('from Sign in, shows no account for an unknown Telegram and creates nothing until asked', async () => {
    const page = await telegramOnSignIn()
    expect(api.login).toHaveBeenCalledWith(TELEGRAM_USER, false)
    expect(page.get('[data-test=no-account]').text()).toContain('No Yosan account uses this Telegram.')
    expect(api.signUpWithProvenTelegram).not.toHaveBeenCalled()
  })

  it('creates the account from there, and signs in', async () => {
    vi.mocked(api.signUpWithProvenTelegram).mockResolvedValue(SIGNED_IN)
    const page = await telegramOnSignIn()
    await click(page, 'no-account-create')
    expect(api.signUpWithProvenTelegram).toHaveBeenCalledTimes(1)
    expect(page.emitted('signed-in')).toHaveLength(1)
  })

  it('goes back to the Sign in way from there', async () => {
    const page = await telegramOnSignIn()
    await click(page, 'no-account-other')
    expect(has(page, 'no-account')).toBe(false)
    expect(has(page, 'to-sign-up')).toBe(true)
  })

  it('goes back to the Sign in way once the kept login has run out', async () => {
    vi.mocked(api.signUpWithProvenTelegram).mockRejectedValue(GONE)
    const page = await telegramOnSignIn()
    await click(page, 'no-account-create')
    expect(has(page, 'no-account')).toBe(false)
    expect(has(page, 'to-sign-up')).toBe(true)
    expect(page.emitted('signed-in')).toBeUndefined()
  })

  it.each<[string, PageOptions, string | null]>([
    ['the Create way', {}, 'choose-sign-up'],
    ['a page with sign-up off', { isSignUpOn: false }, null],
    ['a page with email off', { emailSiteKey: null }, null],
  ])('signs up on %s, as Telegram always has', async (_name, options, choice) => {
    vi.mocked(api.login).mockResolvedValue(SIGNED_IN)
    const page = await openSignIn(options)
    if (choice) await click(page, choice)
    await click(page, 'telegram-sign-in')
    expect(api.login).toHaveBeenCalledWith(TELEGRAM_USER, true)
  })

  it.each(['choose-sign-in', 'choose-sign-up'])('signs a known Telegram in from %s', async (choice) => {
    vi.mocked(api.login).mockResolvedValue(SIGNED_IN)
    const page = await openSignIn()
    await click(page, choice)
    await click(page, 'telegram-sign-in')
    expect(page.emitted('signed-in')).toHaveLength(1)
    expect(has(page, 'no-account')).toBe(false)
  })
})
