// WhatsApp on Account (D71, W3): hidden while Yosan has no number; Connect shows the wa.me
// link and the code; the row notices the chat's "YA" by itself; Disconnect asks first. Someone
// with only WhatsApp can change its number but not disconnect it (D118).
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { CONNECTED_CHECK_MS, type ConnectCode } from '@/lib/whatsapp'
import WhatsAppRow from '@/components/account/WhatsAppRow.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
  deleteJson: vi.fn(),
}))

const NOT_CONNECTED = { is_on: true, connected_at: null }
const CONNECTED = { is_on: true, connected_at: '2026-12-19T10:00:00+00:00' }
const ONLY_WAY_IN = { ...CONNECTED, is_only_way_in: true, is_only_chat: true }
const ONLY_CHAT = { ...CONNECTED, is_only_way_in: false, is_only_chat: true }
const MOVE_WAITING = { ...ONLY_CHAT, is_move_waiting: true, operator_contact: 'op@example.test' }
const ON_NEW_NUMBER = { ...ONLY_WAY_IN, connected_at: '2026-12-27T09:00:00+00:00' }

function codeFor(minutesLeft: number): ConnectCode {
  return {
    code: '482913',
    message: 'HUBUNGKAN 482913',
    link: 'https://wa.me/628000000001?text=HUBUNGKAN%20482913',
    number: '628000000001',
    minutes: 5,
    expires_at: new Date(Date.now() + minutesLeft * 60_000).toISOString(),
  }
}

async function row(state: object) {
  vi.mocked(api.getJson).mockResolvedValue(state)
  const view = mount(WhatsAppRow)
  await flushPromises()
  return view
}

beforeEach(() => vi.clearAllMocks())
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function onScreen(isPhone: boolean): void {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: isPhone && query.includes('max-width') }))
}

describe('WhatsApp on Account', () => {
  it('stays hidden while Yosan has no WhatsApp number', async () => {
    const view = await row({ is_on: false, connected_at: null })
    expect(view.find('[data-test=whatsapp-row]').exists()).toBe(false)
  })

  it('connect shows the link that sends the code, and the code to type by hand', async () => {
    vi.mocked(api.postJson).mockResolvedValue(codeFor(5))
    const view = await row(NOT_CONNECTED)
    await view.get('[data-test=whatsapp-connect]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/whatsapp/code')
    expect(view.get('[data-test=whatsapp-link]').attributes('href')).toBe(codeFor(5).link)
    expect(view.get('[data-test=whatsapp-code]').text()).toContain('HUBUNGKAN 482913')
  })

  it('notices by itself when the chat has connected', async () => {
    vi.useFakeTimers()
    vi.mocked(api.postJson).mockResolvedValue(codeFor(5))
    const view = await row(NOT_CONNECTED)
    await view.get('[data-test=whatsapp-connect]').trigger('click')
    await flushPromises()
    vi.mocked(api.getJson).mockResolvedValue(CONNECTED)
    await vi.advanceTimersByTimeAsync(CONNECTED_CHECK_MS)
    expect(view.find('[data-test=whatsapp-code]').exists()).toBe(false)
    expect(view.find('[data-test=whatsapp-connected]').exists()).toBe(true)
  })

  it('stops asking once the code has run out', async () => {
    vi.useFakeTimers()
    vi.mocked(api.postJson).mockResolvedValue(codeFor(0))
    const view = await row(NOT_CONNECTED)
    await view.get('[data-test=whatsapp-connect]').trigger('click')
    await flushPromises()
    const asked = vi.mocked(api.getJson).mock.calls.length
    await vi.advanceTimersByTimeAsync(CONNECTED_CHECK_MS * 3)
    expect(vi.mocked(api.getJson).mock.calls.length).toBe(asked)
    expect(view.find('[data-test=whatsapp-connect]').exists()).toBe(true)
  })

  it('disconnect asks first, then disconnects', async () => {
    vi.mocked(api.deleteJson).mockResolvedValue({ status: 'disconnected' })
    const view = await row(CONNECTED)
    await view.get('[data-test=whatsapp-disconnect]').trigger('click')
    expect(api.deleteJson).not.toHaveBeenCalled()
    vi.mocked(api.getJson).mockResolvedValue(NOT_CONNECTED)
    await view.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(api.deleteJson).toHaveBeenCalledWith('/api/whatsapp')
    expect(view.find('[data-test=whatsapp-connect]').exists()).toBe(true)
  })

  it('on a computer, shows the link as a QR code to scan with the phone', async () => {
    onScreen(false)
    vi.mocked(api.postJson).mockResolvedValue(codeFor(5))
    const view = await row(NOT_CONNECTED)
    await view.get('[data-test=whatsapp-connect]').trigger('click')
    await flushPromises()
    const picture = view.get('[data-test=qr-code]')
    expect(picture.attributes('src')).toMatch(/^data:image\/svg\+xml/)
    expect(picture.attributes('alt')).toBeTruthy()
  })

  it('on a phone, shows no QR code: the link opens WhatsApp itself', async () => {
    onScreen(true)
    vi.mocked(api.postJson).mockResolvedValue(codeFor(5))
    const view = await row(NOT_CONNECTED)
    await view.get('[data-test=whatsapp-connect]').trigger('click')
    await flushPromises()
    expect(view.find('[data-test=qr-code]').exists()).toBe(false)
    expect(view.find('[data-test=whatsapp-link]').exists()).toBe(true)
  })
})

describe('WhatsApp as the only way in', () => {
  it('offers a change of number and says why, with no Disconnect', async () => {
    const view = await row(ONLY_WAY_IN)
    expect(view.find('[data-test=whatsapp-disconnect]').exists()).toBe(false)
    expect(view.find('[data-test=whatsapp-change-number]').exists()).toBe(true)
    expect(view.text()).toContain('your only way into Yosan')
  })

  it('offers Disconnect, and no change of number, to someone with another way in', async () => {
    const view = await row({ ...CONNECTED, is_only_way_in: false, is_only_chat: false })
    expect(view.find('[data-test=whatsapp-disconnect]').exists()).toBe(true)
    expect(view.find('[data-test=whatsapp-change-number]').exists()).toBe(false)
  })

  it('with an email but no Telegram, still only changes the number (bug 138)', async () => {
    const view = await row(ONLY_CHAT)
    expect(view.find('[data-test=whatsapp-disconnect]').exists()).toBe(false)
    expect(view.find('[data-test=whatsapp-change-number]').exists()).toBe(true)
    expect(view.text()).toContain('your only chat with Yosan')
  })

  it('a waiting move says to send the code from the number connected now, and whom to ask', async () => {
    const view = await row(MOVE_WAITING)
    const waiting = view.get('[data-test=whatsapp-move-waiting]').text()
    expect(waiting).toContain('from the WhatsApp connected now')
    expect(waiting).toContain('op@example.test')
  })

  it('keeps the code on screen until the new number has taken over', async () => {
    vi.useFakeTimers()
    vi.mocked(api.postJson).mockResolvedValue(codeFor(5))
    const view = await row(ONLY_WAY_IN)
    await view.get('[data-test=whatsapp-change-number]').trigger('click')
    await flushPromises()
    await vi.advanceTimersByTimeAsync(CONNECTED_CHECK_MS)
    expect(view.find('[data-test=whatsapp-code]').exists()).toBe(true) // still the old number
    vi.mocked(api.getJson).mockResolvedValue(ON_NEW_NUMBER)
    await vi.advanceTimersByTimeAsync(CONNECTED_CHECK_MS)
    expect(view.find('[data-test=whatsapp-code]').exists()).toBe(false)
    expect(view.find('[data-test=whatsapp-change-number]').exists()).toBe(true)
  })

  it('a code that runs out leaves the old number connected, and offers the change again', async () => {
    vi.useFakeTimers()
    vi.mocked(api.postJson).mockResolvedValue(codeFor(0))
    const view = await row(ONLY_WAY_IN)
    await view.get('[data-test=whatsapp-change-number]').trigger('click')
    await flushPromises()
    await vi.advanceTimersByTimeAsync(CONNECTED_CHECK_MS)
    expect(view.find('[data-test=whatsapp-connected]').exists()).toBe(true)
    expect(view.find('[data-test=whatsapp-change-number]').exists()).toBe(true)
  })
})
