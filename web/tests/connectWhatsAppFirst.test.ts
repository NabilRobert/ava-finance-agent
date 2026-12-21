// WhatsApp as a web sign-up's first chat (D87): offered under Connect Telegram with web
// sign-up on (D94) while Yosan has a WhatsApp number, a code to send, the same wait on
// /api/me, and WhatsApp's own done state, since such an account has no Telegram name.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ConnectTelegram from '@/components/signin/ConnectTelegram.vue'
import * as api from '@/lib/api'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const LINK = { url: 'https://t.me/ava_bot?start=connect_abc', minutes: 5 }
const CODE_MINUTES = 5
const STILL_WAITING = { signed_in: true, status: 'pending', has_telegram: false }
const LET_IN_BY_WHATSAPP = { signed_in: true, status: 'approved', has_telegram: false, display_name: null }
let me: object = STILL_WAITING
let isOn = true
let isOffered = true // WEB_SIGNUP_ON, as App passes it from /api/me

function code(): object {
  const expires = new Date(Date.now() + CODE_MINUTES * 60_000)
  return {
    code: '482913',
    message: 'HUBUNGKAN 482913',
    link: 'https://wa.me/628000000001?text=HUBUNGKAN%20482913',
    number: '628000000001',
    minutes: CODE_MINUTES,
    expires_at: expires.toISOString(),
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers()
  me = STILL_WAITING
  isOn = true
  isOffered = true
  vi.stubGlobal('matchMedia', () => ({ matches: true })) // a phone: no QR code to draw
  vi.mocked(api.getJson).mockImplementation(async (path: string) =>
    path === '/api/whatsapp' ? { is_on: isOn, connected_at: null } : me,
  )
  vi.mocked(api.postJson).mockImplementation(async (path: string) => (path === '/api/whatsapp/code' ? code() : LINK))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

async function openConnect(): Promise<VueWrapper> {
  const page = mount(ConnectTelegram, { props: { isWhatsAppOffered: isOffered } })
  await flushPromises()
  return page
}

async function connectWhatsApp(page: VueWrapper): Promise<void> {
  await page.get('[data-test=connect-whatsapp] [data-test=whatsapp-connect]').trigger('click')
  await flushPromises()
}

const askedForMe = (): number => vi.mocked(api.getJson).mock.calls.filter(([path]) => path === '/api/me').length

describe('WhatsApp as the first chat', () => {
  it('is offered under Telegram while Yosan has a WhatsApp number', async () => {
    const page = await openConnect()
    expect(page.find('[data-test=open-telegram]').exists()).toBe(true)
    expect(page.find('[data-test=connect-whatsapp]').exists()).toBe(true)
  })

  it('is not offered while Yosan has no WhatsApp number', async () => {
    isOn = false
    const page = await openConnect()
    expect(page.find('[data-test=connect-whatsapp]').exists()).toBe(false)
  })

  it('is not offered with web sign-up switched off', async () => {
    isOffered = false
    const page = await openConnect()
    expect(page.find('[data-test=open-telegram]').exists()).toBe(true)
    expect(page.find('[data-test=connect-whatsapp]').exists()).toBe(false)
  })

  it('keeps waiting for WhatsApp when a new Telegram link is made', async () => {
    const page = await openConnect()
    await connectWhatsApp(page)
    await vi.advanceTimersByTimeAsync(5 * 60_000) // the Telegram link has run out
    await page.get('[data-test=new-link]').trigger('click')
    await flushPromises()
    const asked = askedForMe()
    await vi.advanceTimersByTimeAsync(30_000)
    expect(askedForMe()).toBeGreaterThan(asked)
  })

  it('shows the code to send and starts waiting for the account to be let in', async () => {
    const page = await openConnect()
    await connectWhatsApp(page)
    expect(api.postJson).toHaveBeenCalledWith('/api/whatsapp/code')
    expect(page.get('[data-test=whatsapp-link]').attributes('href')).toContain('wa.me')
    await vi.advanceTimersByTimeAsync(3_000)
    expect(askedForMe()).toBeGreaterThan(0)
  })

  it("says WhatsApp is connected once the chat's YA lets the account in", async () => {
    const page = await openConnect()
    await connectWhatsApp(page)
    me = LET_IN_BY_WHATSAPP
    await vi.advanceTimersByTimeAsync(3_000)
    const done = page.get('[data-test=connect-done]')
    expect(page.text()).toContain('WhatsApp is connected')
    expect(done.find('[data-test=connected-telegram]').exists()).toBe(false)
    await done.get('button').trigger('click')
    expect(page.emitted('connected')).toHaveLength(1)
  })

  it('keeps waiting for WhatsApp after the Telegram link runs out', async () => {
    const page = await openConnect()
    await page.get('[data-test=open-telegram]').trigger('click')
    await vi.advanceTimersByTimeAsync(4 * 60_000)
    await connectWhatsApp(page)
    await vi.advanceTimersByTimeAsync(2 * 60_000) // the Telegram link has run out
    expect(page.text()).toContain('The link has expired')
    const asked = askedForMe()
    await vi.advanceTimersByTimeAsync(30_000)
    expect(askedForMe()).toBeGreaterThan(asked)
  })

  it('goes back to the button once the code runs out', async () => {
    const page = await openConnect()
    await connectWhatsApp(page)
    await vi.advanceTimersByTimeAsync(CODE_MINUTES * 60_000)
    expect(page.find('[data-test=whatsapp-code]').exists()).toBe(false)
    expect(page.find('[data-test=connect-whatsapp] [data-test=whatsapp-connect]').exists()).toBe(true)
  })
})
