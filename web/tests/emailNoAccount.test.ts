// The code page when a Sign in code proves an inbox that no account uses (the Sign in / Create
// choice): the server opens nothing and answers 404 no_account, so the page says so and offers
// Create an account or another email. EmailCode is mounted on its own, with the server's
// answers faked one state at a time, and Cloudflare's check always passing. NoAccount's own
// behaviour (busy, other failures) is in noAccount.test.ts; here, how EmailCode wires it.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import EmailCode from '@/components/signin/EmailCode.vue'
import { i18n, switchLang } from '@/i18n'
import { ApiError } from '@/lib/api'
import * as email from '@/lib/emailSignin'

vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  askEmailCode: vi.fn(),
  loginWithEmailCode: vi.fn(),
  resetPassword: vi.fn(),
  signUpWithProvenEmail: vi.fn(),
}))

const RINA = 'rina@example.com'
const SENT = { minutes: 5, code_digits: 6 }
const SIGNED_IN = { status: 'unregistered', csrf_token: 'csrf' }
const NO_ACCOUNT = new ApiError(404, 'no Yosan account uses this email', { reason: 'no_account' })

beforeEach(() => {
  vi.clearAllMocks()
  switchLang('en') // the default language is Indonesian
  window.turnstile = {
    render: (_element, options) => {
      options.callback('token-1')
      return 'widget'
    },
    reset: () => undefined,
    remove: () => undefined,
  }
})
afterEach(() => {
  vi.useRealTimers()
  delete window.turnstile
})

async function openCodePage(isSignUp = false, isReset = false): Promise<VueWrapper> {
  const page = mount(EmailCode, {
    props: { email: RINA, sent: SENT, siteKey: 'site-key', isSignUp, isReset },
    global: { stubs: { RouterLink: true } }, // WelcomeLayout's links; no router is needed here
  })
  await flushPromises()
  return page
}

async function typeCode(page: VueWrapper, code = '482931'): Promise<void> {
  const boxes = page.findAll('[role=group] input')
  for (const [index, digit] of [...code].entries()) await boxes[index]?.setValue(digit)
  await flushPromises()
}

async function openNoAccount(): Promise<VueWrapper> {
  vi.mocked(email.loginWithEmailCode).mockRejectedValue(NO_ACCOUNT)
  const page = await openCodePage()
  await typeCode(page)
  return page
}

function buttonNamed(page: VueWrapper, words: string): ReturnType<VueWrapper['findAll']>[number] | undefined {
  return page.findAll('button').find((button) => button.text() === words)
}

describe('a Sign in code for an inbox on no account', () => {
  it('says no account uses the address, and opens nothing', async () => {
    const page = await openNoAccount()
    expect(page.get('[data-test=no-account]').text()).toBe(`No Yosan account uses ${RINA}.`)
    expect(page.text()).toContain('No account yet')
    expect(page.find('[data-test=code-form]').exists()).toBe(false)
    expect(email.signUpWithProvenEmail).not.toHaveBeenCalled()
    expect(page.emitted('signed-in')).toBeUndefined()
  })

  // Turnstile guards only "Send again", which this state doesn't offer; the step is Sign in's.
  it('names Sign in as its step and shows no Cloudflare check', async () => {
    const page = await openNoAccount()
    expect(page.text()).toContain('Sign in')
    expect(page.text()).not.toContain('Check your email')
    expect(page.find('[data-test=turnstile]').exists()).toBe(false)
  })

  it('creates the account with the proven inbox and signs in', async () => {
    vi.mocked(email.signUpWithProvenEmail).mockResolvedValue(SIGNED_IN)
    const page = await openNoAccount()
    await page.get('[data-test=no-account-create]').trigger('click')
    await flushPromises()
    expect(email.signUpWithProvenEmail).toHaveBeenCalledTimes(1)
    expect(page.emitted('signed-in')).toHaveLength(1)
  })

  it('goes back to the email form to try another email', async () => {
    const page = await openNoAccount()
    await page.get('[data-test=no-account-other]').trigger('click')
    expect(page.emitted('change-email')).toHaveLength(1)
    expect(email.signUpWithProvenEmail).not.toHaveBeenCalled()
  })

  it('offers a new code when Create comes after the time ran out', async () => {
    vi.mocked(email.signUpWithProvenEmail).mockRejectedValue(new ApiError(410, 'that code is used or expired', {}))
    const page = await openNoAccount()
    await page.get('[data-test=no-account-create]').trigger('click')
    await flushPromises()
    expect(page.find('[data-test=no-account]').exists()).toBe(false)
    expect(page.get('[data-test=code-expired]').text()).toContain("That code doesn't work any more")
    expect(page.emitted('signed-in')).toBeUndefined()
  })
})

describe('a refusal the code page has no words of its own for', () => {
  it('says what went wrong instead of only clearing the boxes', async () => {
    const outOfReach = new ApiError(503, 'not ready', {})
    vi.mocked(email.loginWithEmailCode).mockRejectedValue(outOfReach)
    const page = await openCodePage()
    await typeCode(page)
    expect(page.get('[data-test=sign-in-problem]').text()).toBe(email.emailFailureMessage(outOfReach))
  })

  it('drops what went wrong once a new code is sent', async () => {
    vi.useFakeTimers()
    vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
    vi.mocked(email.loginWithEmailCode).mockRejectedValue(new ApiError(503, 'not ready', {}))
    const page = await openCodePage()
    await typeCode(page)
    await vi.advanceTimersByTimeAsync(60_000) // the wait before a code can be sent again
    await page.get('[data-test=resend]').trigger('click')
    await flushPromises()
    expect(page.find('[data-test=sign-in-problem]').exists()).toBe(false)
  })

  it('keeps its own words for a wrong code', async () => {
    vi.mocked(email.loginWithEmailCode).mockRejectedValue(new ApiError(401, 'wrong', { tries_left: 3 }))
    const page = await openCodePage()
    await typeCode(page)
    expect(page.find('[data-test=sign-in-problem]').exists()).toBe(false)
    expect(page.text()).toContain('Wrong code. 3 tries left.')
  })

  it("keeps a reset's own words for a password that's too short", async () => {
    vi.mocked(email.resetPassword).mockRejectedValue(new ApiError(422, 'too short', {}))
    const page = await openCodePage(false, true)
    await typeCode(page)
    await page.get('[data-test=reset-password] input').setValue('teh manis tiap sore')
    await page.get('[data-test=code-form]').trigger('submit')
    await flushPromises()
    expect(page.find('[data-test=sign-in-problem]').exists()).toBe(false)
    expect(page.text()).toContain(i18n.global.t('email.reset.tooShort'))
  })
})

describe('which way the code is sent', () => {
  it('sends the code as a sign-up on the Create an account way', async () => {
    vi.mocked(email.loginWithEmailCode).mockResolvedValue(SIGNED_IN)
    const page = await openCodePage(true)
    await typeCode(page)
    expect(email.loginWithEmailCode).toHaveBeenCalledWith(RINA, '482931', 'en', true)
  })

  it('sends the code as a sign-in on the Sign in way', async () => {
    vi.mocked(email.loginWithEmailCode).mockResolvedValue(SIGNED_IN)
    const page = await openCodePage()
    await typeCode(page)
    expect(email.loginWithEmailCode).toHaveBeenCalledWith(RINA, '482931', 'en', false)
  })
})

// The way-out rule (as for Connect Telegram): no state of the code page is a dead end.
describe('every state of the code page has a way out', () => {
  async function openWith(refusal: ApiError | null): Promise<VueWrapper> {
    if (refusal === null) return openCodePage()
    vi.mocked(email.loginWithEmailCode).mockRejectedValue(refusal)
    const page = await openCodePage()
    await typeCode(page)
    return page
  }

  const states: { name: string; refusal: ApiError | null; leave: string }[] = [
    { name: 'the code boxes', refusal: null, leave: 'Change email' },
    { name: 'a wrong code', refusal: new ApiError(401, 'wrong', { tries_left: 3 }), leave: 'Change email' },
    { name: 'a gone code', refusal: new ApiError(410, 'gone', {}), leave: 'Change email' },
    { name: 'no account', refusal: NO_ACCOUNT, leave: 'Try another email' },
  ]

  it.each(states)('leaves $name for the email form', async ({ refusal, leave }) => {
    const page = await openWith(refusal)
    const button = buttonNamed(page, leave)
    expect(button).toBeDefined()
    expect(button?.attributes('disabled')).toBeUndefined()
    await button?.trigger('click')
    expect(page.emitted('change-email')).toHaveLength(1)
  })
})
