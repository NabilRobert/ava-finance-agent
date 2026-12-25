// WhatsApp on the Connect Telegram step (D87, D94): offered only while web sign-up is on,
// its code keeps the page asking /api/me after the Telegram link runs out, and once the
// chat's "YA" lets the account in, done says WhatsApp is connected, with no Telegram name.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ConnectTelegram from '@/components/signin/ConnectTelegram.vue'
import * as api from '@/lib/api'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const LINK_MINUTES = 5
const MS_PER_MINUTE = 60_000
const LINK = { url: 'https://t.me/ava_bot?start=connect_abc', minutes: LINK_MINUTES }
const WHATSAPP_CODE = {
  code: '482913',
  message: 'HUBUNGKAN 482913',
  link: 'https://wa.me/628000000001?text=HUBUNGKAN%20482913',
  number: '628000000001',
  minutes: 15, // outlives the Telegram link
  expires_at: new Date(Date.now() + 15 * MS_PER_MINUTE).toISOString(),
}
let me: object = { signed_in: true, status: 'pending', has_telegram: false }

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers()
  me = { signed_in: true, status: 'pending', has_telegram: false }
  vi.stubGlobal('matchMedia', () => ({ matches: true })) // a phone: no QR code to draw
  vi.mocked(api.getJson).mockImplementation(async (path: string) =>
    path === '/api/whatsapp' ? { is_on: true, connected_at: null } : me,
  )
  vi.mocked(api.postJson).mockImplementation(async (path: string) =>
    path === '/api/whatsapp/code' ? WHATSAPP_CODE : LINK,
  )
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

async function openConnect(isSignUpOn: boolean): Promise<VueWrapper> {
  const page = mount(ConnectTelegram, { props: { isSignUpOn } })
  await flushPromises()
  return page
}

describe('WhatsApp on the Connect Telegram step', () => {
  it('is not offered while web sign-up is off', async () => {
    const page = await openConnect(false)
    expect(page.find('[data-test=connect-whatsapp]').exists()).toBe(false)
  })

  it('is offered while web sign-up is on', async () => {
    const page = await openConnect(true)
    expect(page.find('[data-test=whatsapp-connect]').exists()).toBe(true)
  })

  it('keeps asking after the Telegram link runs out, then says WhatsApp is connected', async () => {
    const page = await openConnect(true)
    await page.get('[data-test=whatsapp-connect]').trigger('click')
    await vi.advanceTimersByTimeAsync(LINK_MINUTES * MS_PER_MINUTE + 1_000)
    expect(page.text()).toContain('The link has expired')
    me = { signed_in: true, status: 'approved', has_telegram: false, display_name: null }
    await vi.advanceTimersByTimeAsync(3_000)
    expect(page.text()).toContain('WhatsApp is connected')
    const done = page.get('[data-test=connect-done]')
    expect(done.text()).toContain('Yosan answers your WhatsApp messages.')
    expect(done.text()).not.toContain('Connected as')
  })

  it('keeps asking when a new Telegram link is made while a WhatsApp code is out', async () => {
    const page = await openConnect(true)
    await page.get('[data-test=whatsapp-connect]').trigger('click')
    await vi.advanceTimersByTimeAsync(LINK_MINUTES * MS_PER_MINUTE + 1_000)
    await page.get('[data-test=new-link]').trigger('click')
    await flushPromises()
    const asked = vi.mocked(api.getJson).mock.calls.length
    await vi.advanceTimersByTimeAsync(3_000)
    expect(vi.mocked(api.getJson).mock.calls.length).toBeGreaterThan(asked)
  })

  it("folds Telegram's steps away once a WhatsApp code is out, keeping its button", async () => {
    const page = await openConnect(true)
    expect(page.find('[data-test=connect-steps]').exists()).toBe(true)
    await page.get('[data-test=whatsapp-connect]').trigger('click')
    await flushPromises()
    // the WhatsApp code card brings its own numbered steps, so look for Telegram's by name
    expect(page.find('[data-test=connect-steps]').exists()).toBe(false)
    expect(page.find('[data-test=open-telegram]').exists()).toBe(true)
  })
})
