// A bot's /web link opened while signed in (bug 118): the link's code page shows instead of
// the token being dropped, so a pending sign-up stuck on Connect Telegram can reach the main
// account it names. Signing in replaces the session; leaving, or a dead link, keeps it as it
// was. The token still comes off the address bar and the history (D30). The page says whose
// session the code replaces and whose it opens, keeping the current one is the main button,
// and the code waits for the switch button instead of signing in as its last box fills
// (bug 120: a link and code passed on by someone else).
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import App from '@/App.vue'
import LinkSignIn from '@/components/signin/LinkSignIn.vue'
import { switchLang } from '@/i18n'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import * as emailSignin from '@/lib/emailSignin'
import type { Me } from '@/lib/types'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
  previewLink: vi.fn(),
  loginWithLink: vi.fn(),
}))
vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  connectTelegramLink: vi.fn(),
}))

const LINK = '/#signin=abcDEF123_-abcDEF123_-abcDEF12'
const MAIN = { display_name: 'Rina Wulandari', username: 'rinawu', tries_left: 5, code_digits: 6, minutes: 10 }
const PENDING_SIGNUP: Partial<Me> = {
  signed_in: true,
  status: 'pending',
  has_telegram: false,
  needs_agreement: false,
  csrf_token: 'pending-session',
}
const APPROVED: Partial<Me> = {
  signed_in: true,
  status: 'approved',
  has_telegram: true,
  needs_agreement: false,
  needs_setup: false,
  csrf_token: 'main-session',
}

let me: Partial<Me> = PENDING_SIGNUP

beforeEach(() => {
  vi.clearAllMocks()
  switchLang('en')
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
    if (path === '/api/businesses') return { businesses: [] }
    return { entries: [], totals_minor_units: {}, is_truncated: false, since: '2026-01-01', months: [] }
  })
  vi.mocked(emailSignin.connectTelegramLink).mockResolvedValue({
    url: 'https://t.me/ava_bot?start=connect_x',
    minutes: 5,
  })
  vi.mocked(api.previewLink).mockResolvedValue(MAIN)
})

async function openWith(signedInAs: Partial<Me>, path = LINK) {
  me = signedInAs
  const router = createAvaRouter(createMemoryHistory())
  await router.push(path)
  const app = mount(App, { global: { plugins: [router] }, attachTo: document.body })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return { app, router }
}

async function keepSession(app: ReturnType<typeof mount>): Promise<void> {
  const keep = app.findAll('button').find((button) => button.text() === 'Keep my current sign-in')
  if (!keep) throw new Error('the link page lost its way back to the current session')
  await keep.trigger('click')
  await flushPromises()
}

async function typeCode(app: ReturnType<typeof mount>, code: string): Promise<void> {
  const boxes = app.findAll('[role=group] input')
  for (const [index, digit] of [...code].entries()) await boxes[index]?.setValue(digit)
  await flushPromises()
}

async function switchAccount(app: ReturnType<typeof mount>, code: string): Promise<void> {
  await typeCode(app, code)
  await app.get('[data-test=link-submit]').trigger('click')
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
}

describe('a /web link opened while signed in', () => {
  it('on a pending sign-up, signs in as the account the link names', async () => {
    const { app, router } = await openWith(PENDING_SIGNUP)
    expect(router.currentRoute.value.hash).toBe('') // off the address bar and the history
    expect(app.get('[data-test=link-person]').text()).toContain('Rina Wulandari')
    vi.mocked(api.loginWithLink).mockImplementation(async () => {
      me = APPROVED // the web back end started the main account's session
      return { status: 'approved', csrf_token: 'main-session' }
    })
    await switchAccount(app, '123456')
    expect(api.loginWithLink).toHaveBeenCalledWith('abcDEF123_-abcDEF123_-abcDEF12', '123456')
    expect(app.find('[data-test=connect-telegram]').exists()).toBe(false)
    expect(app.find('[data-test=link-person]').exists()).toBe(false)
    expect(app.find('nav[aria-label="Pages"]').exists()).toBe(true) // the main account's pages
  })

  it('on an approved session, its own link signs in again with no error', async () => {
    vi.mocked(api.loginWithLink).mockResolvedValue({ status: 'approved', csrf_token: 'main-session' })
    const { app } = await openWith(APPROVED)
    await switchAccount(app, '123456')
    expect(app.find('[role=alert]').exists()).toBe(false)
    expect(app.find('nav[aria-label="Pages"]').exists()).toBe(true)
  })

  it("says whose sign-in the code replaces, and whose it opens, with each one's handle", async () => {
    const { app } = await openWith({ ...APPROVED, display_name: 'Ari Pratama', username: 'aripra' })
    expect(app.get('[data-test=switch-warning]').text()).toBe(
      "You're signed in as Ari Pratama (@aripra). This code signs you in as Rina Wulandari (@rinawu) instead.",
    )
  })

  it('says so when the current sign-in has no Telegram name', async () => {
    const { app } = await openWith(PENDING_SIGNUP)
    expect(app.get('[data-test=switch-warning]').text()).toBe(
      "You're already signed in. This code signs you in as Rina Wulandari (@rinawu) instead.",
    )
  })

  it('makes keeping the current sign-in the main button, and switching the quiet one', async () => {
    const { app } = await openWith(APPROVED)
    expect(app.get('[data-test=keep-session]').classes()).toContain('btn-primary')
    expect(app.get('[data-test=link-submit]').classes()).toContain('btn-quiet')
    expect(app.get('[data-test=link-submit]').text()).toBe('Switch to this account')
  })

  it('does not switch accounts as the last box fills, only on the switch button', async () => {
    vi.mocked(api.loginWithLink).mockResolvedValue({ status: 'approved', csrf_token: 'main-session' })
    const { app } = await openWith(APPROVED)
    await typeCode(app, '123456')
    expect(api.loginWithLink).not.toHaveBeenCalled()
    await app.get('[data-test=link-submit]').trigger('click')
    expect(api.loginWithLink).toHaveBeenCalledWith('abcDEF123_-abcDEF123_-abcDEF12', '123456')
  })

  it('can be left, keeping the session as it was', async () => {
    const { app } = await openWith(PENDING_SIGNUP)
    await keepSession(app)
    expect(api.loginWithLink).not.toHaveBeenCalled()
    expect(app.find('[data-test=connect-telegram]').exists()).toBe(true)
  })

  it('used or expired: says so, and keeps the session as it was', async () => {
    vi.mocked(api.previewLink).mockRejectedValue(new ApiError(410, 'gone'))
    const { app } = await openWith(PENDING_SIGNUP)
    expect(app.get('[data-test=link-gone]').text()).toContain('This link is used, expired, or locked')
    await keepSession(app)
    expect(api.loginWithLink).not.toHaveBeenCalled()
    expect(app.find('[data-test=connect-telegram]').exists()).toBe(true)
  })

  it('opened in a tab already showing Yosan, shows the code page too', async () => {
    const { app, router } = await openWith(PENDING_SIGNUP, '/')
    expect(app.find('[data-test=connect-telegram]').exists()).toBe(true)
    await router.push(LINK)
    await flushPromises()
    expect(router.currentRoute.value.hash).toBe('')
    expect(app.find('[data-test=link-person]').exists()).toBe(true)
  })
})

// Enter in a code box submits the form (evidence 105). The boxes are stood in for by one
// field that never says it's complete, so signing in can come only from that submit.
describe('Enter on the code page', () => {
  const PlainCode = defineComponent({
    props: { modelValue: { type: String, default: '' } },
    emits: ['update:modelValue'],
    setup(props, { emit, expose }) {
      expose({ focus: () => undefined })
      return () =>
        h('input', {
          'data-test': 'plain-code',
          value: props.modelValue,
          onInput: (event: Event) => {
            if (event.target instanceof HTMLInputElement) emit('update:modelValue', event.target.value)
          },
        })
    },
  })

  async function pressEnter(isSignedIn: boolean): Promise<void> {
    const page = mount(LinkSignIn, {
      props: { token: 'abcDEF123_-abcDEF123_-abcDEF12', botUsername: 'ava_bot', isSignedIn },
      global: { stubs: { CodeInput: PlainCode } },
    })
    await flushPromises()
    await page.get('[data-test=plain-code]').setValue('123456')
    await page.get('form').trigger('submit')
    await flushPromises()
  }

  it('does not switch accounts while signed in: only the switch button does', async () => {
    await pressEnter(true)
    expect(api.loginWithLink).not.toHaveBeenCalled()
  })

  it('still signs in while signed out', async () => {
    vi.mocked(api.loginWithLink).mockResolvedValue({ status: 'approved', csrf_token: 'x' })
    await pressEnter(false)
    expect(api.loginWithLink).toHaveBeenCalledWith('abcDEF123_-abcDEF123_-abcDEF12', '123456')
  })
})
