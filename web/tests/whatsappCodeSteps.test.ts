// The WhatsApp code card leads with Open WhatsApp, large and full width on a phone, and three
// numbered steps under it (open, send, reply YA), so nobody has to save Yosan's number; the
// message and number stay below for typing by hand. A code that runs out takes the steps
// with it, and a new code can be asked for.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import WhatsAppRow from '@/components/account/WhatsAppRow.vue'
import WhatsAppCodeCard from '@/components/signin/WhatsAppCodeCard.vue'
import * as api from '@/lib/api'
import { CONNECTED_CHECK_MS, type ConnectCode } from '@/lib/whatsapp'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const CHAT = 'https://wa.me/628000000001'
const NOT_CONNECTED = { is_on: true, connected_at: null }

function codeFor(minutesLeft: number): ConnectCode {
  return {
    code: '482913',
    message: 'HUBUNGKAN 482913',
    link: `${CHAT}?text=HUBUNGKAN%20482913`,
    number: '628000000001',
    minutes: 5,
    expires_at: new Date(Date.now() + minutesLeft * 60_000).toISOString(),
  }
}

beforeEach(() => vi.clearAllMocks())
afterEach(() => vi.useRealTimers())

const card = (isPhone: boolean): VueWrapper => mount(WhatsAppCodeCard, { props: { code: codeFor(5), isPhone } })

describe('the code card', () => {
  it('on a phone, leads with a large full-width Open WhatsApp', () => {
    const link = card(true).get('[data-test=whatsapp-link]')
    expect(link.classes()).toContain('w-full')
    expect(link.classes()).not.toContain('btn-sm')
    expect(link.element.parentElement?.firstElementChild).toBe(link.element)
  })

  it('numbers three steps under Open WhatsApp: open, send, reply YA', () => {
    const steps = card(true)
      .findAll('[data-test=whatsapp-steps] li')
      .map((step) => step.text())
    expect(steps).toEqual([
      "1Tap Open WhatsApp. No need to save Yosan's number.",
      '2Press Send. The message is already typed in.',
      "3Reply YA in that chat within 5 minutes. This page changes by itself once you're connected.",
    ])
  })

  it('keeps the message and number for typing by hand below the steps', () => {
    const html = card(true).html()
    expect(html.indexOf('whatsapp-steps')).toBeLessThan(html.indexOf('whatsapp-by-hand'))
    expect(card(true).get('[data-test=whatsapp-by-hand]').text()).toContain('HUBUNGKAN 482913')
  })

  it('opens WhatsApp with a plain https link in a new tab', () => {
    const link = card(true).get('[data-test=whatsapp-link]')
    expect(link.attributes('href')).toBe(codeFor(5).link)
    expect([link.attributes('target'), link.attributes('rel')]).toEqual(['_blank', 'noopener noreferrer'])
  })
})

describe('the code card on Account', () => {
  it('takes the steps away when the code runs out and offers a new code', async () => {
    vi.useFakeTimers()
    vi.mocked(api.postJson).mockResolvedValue(codeFor(0))
    vi.mocked(api.getJson).mockResolvedValue(NOT_CONNECTED)
    const view = mount(WhatsAppRow)
    await flushPromises()
    await view.get('[data-test=whatsapp-connect]').trigger('click')
    await flushPromises()
    await vi.advanceTimersByTimeAsync(CONNECTED_CHECK_MS)
    expect(view.find('[data-test=whatsapp-steps]').exists()).toBe(false)
    vi.mocked(api.postJson).mockResolvedValue(codeFor(5))
    await view.get('[data-test=whatsapp-connect]').trigger('click')
    await flushPromises()
    expect(view.find('[data-test=whatsapp-steps]').exists()).toBe(true)
  })
})
