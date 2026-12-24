// Email sign-in and forgot password (D74, D82, D92; boards SignIn, SignInPassword, PasswordWrong, PasswordPaused,
// TooManyCodes, CodeSent, CodeWrong, CodeExpired). Cloudflare's check always passes here,
// as its test keys do, and the server's answers are faked one state at a time.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import SignIn from '@/components/signin/SignIn.vue'
import { ApiError } from '@/lib/api'
import { keptCodeStep } from '@/lib/codeStep'
import * as email from '@/lib/emailSignin'
import type { TurnstileOptions } from '@/lib/turnstile'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  askEmailCode: vi.fn(),
  loginWithEmailCode: vi.fn(),
  loginWithPassword: vi.fn(),
  resetPassword: vi.fn(),
}))

const RINA = 'rina@example.com'
const SENT = { status: 'sent', minutes: 5, code_digits: 6 }
const SIGNED_IN = { status: 'approved', csrf_token: 'csrf' }

// Cloudflare's always-pass test key: every widget hands a token at once, and a fresh one
// after each reset, as the real widget does.
function passingTurnstile(): void {
  let options: TurnstileOptions | null = null
  window.turnstile = {
    render: (_element, given) => {
      options = given
      given.callback('token-1')
      return 'widget'
    },
    reset: () => options?.callback('token-2'),
    remove: () => undefined,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  passingTurnstile()
})
afterEach(() => {
  vi.useRealTimers()
  delete window.turnstile
})

async function openSignIn(emailSiteKey: string | null = 'site-key'): Promise<VueWrapper> {
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const page = mount(SignIn, {
    props: { botId: '42', botUsername: 'ava_bot', emailSiteKey },
    global: { plugins: [router] },
  })
  await flushPromises()
  return page
}

async function askForCode(page: VueWrapper): Promise<void> {
  await page.get('input[type=email]').setValue(RINA)
  await page.get('[data-test=email-start]').trigger('submit')
  await flushPromises()
}

async function typeCode(page: VueWrapper, code: string): Promise<void> {
  const boxes = page.findAll('[role=group] input')
  for (const [index, digit] of [...code].entries()) await boxes[index]?.setValue(digit)
  await flushPromises()
}

function refusal(status: number, body: Record<string, unknown> = {}): ApiError {
  return new ApiError(status, 'refused', body)
}

describe('the sign-in page while email sign-in is off', () => {
  it('shows only Telegram and the /web link', async () => {
    const page = await openSignIn(null)
    expect(page.find('[data-test=email-start]').exists()).toBe(false)
    expect(page.get('[data-test=telegram-sign-in]').classes()).toContain('btn-primary')
    expect(page.find('a[href="https://t.me/ava_bot"]').exists()).toBe(true)
  })
})

describe('the sign-in page with email sign-in on', () => {
  it('leads with the email form, with Telegram as the quiet way', async () => {
    const page = await openSignIn()
    expect(page.find('[data-test=email-start]').exists()).toBe(true)
    expect(page.get('[data-test=telegram-sign-in]').classes()).toContain('btn-quiet')
    expect(page.text()).toContain('Protected by Cloudflare Turnstile')
  })

  it("sends a code with Cloudflare's token and opens the code page", async () => {
    vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
    const page = await openSignIn()
    await askForCode(page)
    expect(email.askEmailCode).toHaveBeenCalledWith(RINA, 'en', 'token-1')
    // The same words whether or not the address is on an account (D92).
    expect(page.get('[data-test=code-form]').text()).toContain(`If ${RINA} is on a Yosan account, we sent it`)
    expect(page.findAll('[role=group] input')).toHaveLength(6)
  })

  it('says to wait when too many codes were asked for, and holds the button', async () => {
    vi.mocked(email.askEmailCode).mockRejectedValue(refusal(429, { minutes_left: 12 }))
    const page = await openSignIn()
    await askForCode(page)
    expect(page.get('[data-test=code-problem]').text()).toBe('Too many codes. Try again in 12 minutes.')
    expect(page.get('[data-test=send-code]').attributes('disabled')).toBeDefined()
  })

  it("says to try later or use Telegram when codes can't be sent", async () => {
    vi.mocked(email.askEmailCode).mockRejectedValue(new ApiError(503, 'sending_paused'))
    const page = await openSignIn()
    await askForCode(page)
    expect(page.get('[data-test=code-problem]').text()).toBe(
      "Yosan can't send codes right now. Try again later, or sign in with Telegram.",
    )
    expect(email.askEmailCode).toHaveBeenCalledTimes(1) // no retrying
  })

  it("says so when Cloudflare's check fails", async () => {
    vi.mocked(email.askEmailCode).mockRejectedValue(refusal(403))
    const page = await openSignIn()
    await askForCode(page)
    expect(page.get('[data-test=code-problem]').text()).toBe("Cloudflare's check didn't pass. Try again.")
  })
})

describe('signing in with a password', () => {
  async function tryPassword(page: VueWrapper): Promise<void> {
    await page.get('input[type=email]').setValue(RINA)
    await page
      .findAll('button')
      .find((button) => button.text() === 'Use a password')
      ?.trigger('click')
    await page.get('input[type=password]').setValue('kopi susu tiap pagi')
    await page.get('[data-test=email-start]').trigger('submit')
    await flushPromises()
  }

  it('signs in straight away', async () => {
    vi.mocked(email.loginWithPassword).mockResolvedValue(SIGNED_IN)
    const page = await openSignIn()
    await tryPassword(page)
    expect(email.loginWithPassword).toHaveBeenCalledWith(RINA, 'kopi susu tiap pagi', 'token-1')
    expect(page.emitted('signed-in')).toHaveLength(1)
  })

  it('says the email or password is wrong, without saying which', async () => {
    vi.mocked(email.loginWithPassword).mockRejectedValue(refusal(401))
    const page = await openSignIn()
    await tryPassword(page)
    expect(page.text()).toContain('Wrong email or password.')
    expect(page.emitted('signed-in')).toBeUndefined()
  })

  it('a wrong password points to an email code, since a paused one reads the same', async () => {
    vi.mocked(email.loginWithPassword).mockRejectedValue(refusal(401))
    const page = await openSignIn()
    await tryPassword(page)
    expect(page.text()).toContain('After a few tries, sign in with an email code instead.')
  })

  it("spends Cloudflare's token on each password try, and the next try gets a fresh one", async () => {
    vi.mocked(email.loginWithPassword).mockRejectedValue(refusal(401))
    const page = await openSignIn()
    await tryPassword(page)
    await page.get('[data-test=email-start]').trigger('submit')
    await flushPromises()
    expect(vi.mocked(email.loginWithPassword).mock.calls.map((call) => call[2])).toEqual(['token-1', 'token-2'])
  })
})

describe('the code page', () => {
  async function codePage(): Promise<VueWrapper> {
    vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
    const page = await openSignIn()
    await askForCode(page)
    return page
  }

  it('signs in with the right code', async () => {
    vi.mocked(email.loginWithEmailCode).mockResolvedValue(SIGNED_IN)
    const page = await codePage()
    await typeCode(page, '482931')
    expect(email.loginWithEmailCode).toHaveBeenCalledWith(RINA, '482931', 'en', false) // a sign-in, not a sign-up
    expect(page.emitted('signed-in')).toHaveLength(1)
  })

  // The step is kept for the tab (bug 95); once in, a later sign-out starts at the form.
  it('forgets the kept step once signed in', async () => {
    vi.mocked(email.loginWithEmailCode).mockResolvedValue(SIGNED_IN)
    const page = await codePage()
    expect(keptCodeStep()?.email).toBe(RINA)
    await typeCode(page, '482931')
    expect(keptCodeStep()).toBeNull()
  })

  it('says how many tries a wrong code leaves', async () => {
    vi.mocked(email.loginWithEmailCode).mockRejectedValue(refusal(401, { tries_left: 3 }))
    const page = await codePage()
    await typeCode(page, '000000')
    expect(page.text()).toContain('Wrong code. 3 tries left.')
  })

  it('offers a new code once the code is gone', async () => {
    vi.mocked(email.loginWithEmailCode).mockRejectedValue(refusal(410))
    const page = await codePage()
    await typeCode(page, '000000')
    expect(page.get('[data-test=code-expired]').text()).toContain("That code doesn't work any more")
    await page
      .findAll('button')
      .find((button) => button.text() === 'Send a new code')
      ?.trigger('click')
    await flushPromises()
    expect(email.askEmailCode).toHaveBeenCalledTimes(2)
    expect(page.find('[data-test=code-form]').exists()).toBe(true)
  })

  it('treats the last wrong try as a gone code', async () => {
    vi.mocked(email.loginWithEmailCode).mockRejectedValue(refusal(401, { tries_left: 0 }))
    const page = await codePage()
    await typeCode(page, '000000')
    expect(page.find('[data-test=code-expired]').exists()).toBe(true)
  })

  it('lets a code be sent again only after a short wait', async () => {
    vi.useFakeTimers()
    const page = await codePage()
    expect(page.get('[data-test=resend-wait]').text()).toBe('Send again in 1:00')
    await vi.advanceTimersByTimeAsync(60_000)
    expect(page.find('[data-test=resend-wait]').exists()).toBe(false)
    await page.get('[data-test=resend]').trigger('click')
    await flushPromises()
    expect(email.askEmailCode).toHaveBeenCalledTimes(2)
    expect(page.text()).toContain('A new code is on its way.')
  })

  it('goes back to the email form, keeping the address, to change it', async () => {
    const page = await codePage()
    await page
      .findAll('button')
      .find((button) => button.text() === 'Change email')
      ?.trigger('click')
    expect(page.find('[data-test=email-start]').exists()).toBe(true)
    // the address comes back, so a typo is fixed rather than typed again
    expect((page.get('input[type=email]').element as HTMLInputElement).value).toBe(RINA)
  })
})

describe('forgot password', () => {
  async function resetPage(): Promise<VueWrapper> {
    vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
    const page = await openSignIn()
    await page.get('input[type=email]').setValue(RINA)
    await page
      .findAll('button')
      .find((button) => button.text() === 'Use a password')
      ?.trigger('click')
    await page.get('[data-test=forgot-password]').trigger('click')
    await flushPromises()
    return page
  }

  async function saveNewPassword(page: VueWrapper): Promise<void> {
    await typeCode(page, '482931')
    await page.get('[data-test=reset-password] input').setValue('teh manis tiap sore')
    await page.get('[data-test=code-form]').trigger('submit')
    await flushPromises()
  }

  it("sends the sign-in code behind Cloudflare's check and asks for a new password", async () => {
    const page = await resetPage()
    expect(email.askEmailCode).toHaveBeenCalledWith(RINA, 'en', 'token-1')
    expect(page.text()).toContain('Set a new password')
    expect(page.find('[data-test=reset-password]').exists()).toBe(true)
  })

  it('waits for the new password before using the code', async () => {
    const page = await resetPage()
    await typeCode(page, '482931')
    expect(email.resetPassword).not.toHaveBeenCalled()
    expect(email.loginWithEmailCode).not.toHaveBeenCalled()
  })

  it('saves the new password with the code and signs in', async () => {
    vi.mocked(email.resetPassword).mockResolvedValue(SIGNED_IN)
    const page = await resetPage()
    await saveNewPassword(page)
    expect(email.resetPassword).toHaveBeenCalledWith(RINA, '482931', 'teh manis tiap sore', 'en')
    expect(page.emitted('signed-in')).toHaveLength(1)
  })

  it('keeps the code when the server says the password is too short', async () => {
    vi.mocked(email.resetPassword).mockRejectedValue(refusal(422))
    const page = await resetPage()
    await saveNewPassword(page)
    expect(page.text()).toContain('That password is too short.')
    expect(
      page
        .findAll('[role=group] input')
        .map((box) => (box.element as HTMLInputElement).value)
        .join(''),
    ).toBe('482931')
  })
})
