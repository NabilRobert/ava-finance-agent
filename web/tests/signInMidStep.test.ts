// A look away mid sign-in (bug 95): "What is Yosan?" is left out of the code page (and of the
// agreement, setup and Connect Telegram, in their own tests), and the emailed-code step is kept for the tab (lib/codeStep.ts), so the
// agreement's link and Back find the code page again instead of asking for a second code.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, type Router } from 'vue-router'
import * as api from '@/lib/api'
import { keepCodeStep, keptCodeStep } from '@/lib/codeStep'
import * as email from '@/lib/emailSignin'
import type { Me } from '@/lib/types'
import App from '@/App.vue'
import type { TurnstileOptions } from '@/lib/turnstile'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))
vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  askEmailCode: vi.fn(),
}))

const SIGNED_OUT: Partial<Me> = { signed_in: false, email_signin: true, turnstile_site_key: 'site-key' }
const SENT = { status: 'sent', minutes: 5, code_digits: 6 } as const
const MINUTE = 60_000
const AGREEMENT = { version: 1, language: 'en', text: '# Terms\n\nOnly you read your records.' }

beforeEach(() => {
  vi.clearAllMocks()
  window.turnstile = {
    render: (_element, given) => {
      given.callback('token-1') // Cloudflare's always-pass test key
      return 'widget'
    },
    reset: () => undefined,
    remove: () => undefined,
  }
  vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
})

async function openApp(me: Partial<Me>, path = '/'): Promise<{ app: VueWrapper; router: Router }> {
  vi.mocked(api.getJson).mockImplementation(async (asked: string) => {
    if (asked === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
    if (asked === '/api/agreement') return AGREEMENT
    return {}
  })
  const router = createAvaRouter(createMemoryHistory())
  await router.push(path)
  const app = mount(App, { global: { plugins: [router] } })
  await settle()
  return { app, router }
}

async function settle(): Promise<void> {
  await flushPromises()
  await vi.dynamicImportSettled() // pages load on demand
  await flushPromises()
}

async function reachCodePage(app: VueWrapper): Promise<void> {
  await app.get('input[type=email]').setValue('rina@example.com')
  await app.get('[data-test=email-start]').trigger('submit')
  await flushPromises()
}

const isCodePage = (app: VueWrapper): boolean => app.findAll('[role=group] input').length === SENT.code_digits
const hasAboutLink = (app: VueWrapper): boolean => app.find('[data-test=about-link]').exists()

describe('"What is Yosan?" in the foot', () => {
  it('is on the first sign-in screen and the waiting note', async () => {
    expect(hasAboutLink((await openApp(SIGNED_OUT)).app)).toBe(true)
    expect(hasAboutLink((await openApp({ signed_in: true, status: 'pending', has_telegram: true })).app)).toBe(true)
  })

  it('is left out of the code page', async () => {
    const { app } = await openApp(SIGNED_OUT)
    await reachCodePage(app)
    expect(isCodePage(app)).toBe(true)
    expect(hasAboutLink(app)).toBe(false)
  })
})

describe('the code page', () => {
  afterEach(() => vi.useRealTimers())

  it('is still there after a look at the agreement and Back', async () => {
    const { app, router } = await openApp(SIGNED_OUT)
    await reachCodePage(app)
    await router.push('/terms')
    await settle()
    router.back()
    await new Promise((resolve) => setTimeout(resolve, 20)) // the memory history's Back is async
    await settle()
    expect(isCodePage(app)).toBe(true)
    expect(vi.mocked(email.askEmailCode)).toHaveBeenCalledTimes(1)
  })

  // "Send again" at minute 4 gives a code that works until minute 9 (bug 102).
  it('is still there after a resend, a look away and back, while the new code works', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
    let widget: TurnstileOptions | null = null // a resend asks the widget for a fresh token
    window.turnstile = {
      render: (_element, given) => {
        widget = given
        given.callback('token-1')
        return 'widget'
      },
      reset: () => widget?.callback('token-2'),
      remove: () => undefined,
    }
    const { app, router } = await openApp(SIGNED_OUT)
    await reachCodePage(app)
    vi.advanceTimersByTime(4 * MINUTE)
    await flushPromises() // the resend pause is over
    await app.get('[data-test=resend]').trigger('click')
    await flushPromises()
    vi.setSystemTime(Date.now() + 2 * MINUTE)
    await router.push('/terms')
    await settle()
    await router.push('/')
    await settle()
    expect(isCodePage(app)).toBe(true)
    expect(vi.mocked(email.askEmailCode)).toHaveBeenCalledTimes(2)
  })

  it('is forgotten on going back to change the address', async () => {
    const { app } = await openApp(SIGNED_OUT)
    await reachCodePage(app)
    const changeEmail = app.findAll('button').find((button) => button.text() === 'Change email')
    await changeEmail?.trigger('click')
    await flushPromises()
    expect(keptCodeStep()).toBeNull()
  })
})

describe('the kept code step', () => {
  const RINA_STEP = { email: 'rina@example.com', sent: { minutes: 5, code_digits: 6 }, isReset: false, isSignUp: false }
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks() // the blocked-storage spies
  })

  // Tab A kept a step; the code was typed in tab B, so tab A is signed in by the shared cookie
  // without SignIn ever clearing it. A later sign-out there must not name the old address.
  it('is forgotten once the server says this browser is signed in', async () => {
    keepCodeStep(RINA_STEP)
    await openApp({ signed_in: true, status: 'pending', has_telegram: true })
    expect(keptCodeStep()).toBeNull()
  })

  it('is none once its code has run out', () => {
    vi.useFakeTimers()
    keepCodeStep(RINA_STEP)
    vi.advanceTimersByTime(4 * 60_000)
    expect(keptCodeStep()).toEqual(RINA_STEP)
    vi.advanceTimersByTime(60_000)
    expect(keptCodeStep()).toBeNull()
  })

  // A private window or blocked storage throws on every read and write: the sign-in page
  // must still open, just without a kept step.
  it('is none, and keeping one is a no-op, when the storage is blocked', () => {
    const blocked = (): never => {
      throw new DOMException('blocked', 'SecurityError')
    }
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(blocked)
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(blocked)
    expect(() => keepCodeStep(RINA_STEP)).not.toThrow()
    expect(keptCodeStep()).toBeNull()
  })

  it.each([0, 5_000, 6.5])('is none when it says the code has %s digits', (digits) => {
    keepCodeStep({ ...RINA_STEP, sent: { minutes: 5, code_digits: digits } })
    expect(keptCodeStep()).toBeNull()
  })

  it('is none when what the tab keeps under its name is not one', () => {
    sessionStorage.setItem('yosan-code-step', '{"email": 5}')
    expect(keptCodeStep()).toBeNull()
    sessionStorage.setItem('yosan-code-step', '{"email": "rina@example.com", "isReset": false, "sent": {}}')
    expect(keptCodeStep()).toBeNull()
    sessionStorage.setItem('yosan-code-step', 'not json')
    expect(keptCodeStep()).toBeNull()
  })

  it('reads back what was kept', () => {
    const step = { email: 'rina@example.com', sent: { minutes: 5, code_digits: 6 }, isReset: false, isSignUp: false }
    keepCodeStep(step)
    expect(keptCodeStep()).toEqual(step)
  })
})
