// Connect Telegram fits the screen with its way out in view (bug 115): Open Telegram, Sign
// out and Cancel sign-up show with no scroll. The other-device options (QR, Copy link,
// Telegram Web, by hand) start folded, and Sign out and Cancel come before the words that
// explain them. Measured in a real browser on the built page (jsdom has no layout) at
// 1024x768, 1280x720, 1280x800, 1366x768, 1440x900, 1536x864, 1920x1080, 360x640, 375x667,
// 390x844 and 414x896, in id, en and ja, every style, with WhatsApp offered or not; these
// pin the pieces that make it fit.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ConnectTelegram from '@/components/signin/ConnectTelegram.vue'
import * as api from '@/lib/api'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(api.postJson).mockResolvedValue({ url: 'https://t.me/ava_bot?start=connect_abc', minutes: 5 })
})

async function openConnect(): Promise<VueWrapper> {
  const page = mount(ConnectTelegram, { attachTo: document.body })
  await flushPromises()
  return page
}

describe('the connect page on a laptop or a small phone', () => {
  it('opens with the other-device options folded', async () => {
    const page = await openConnect()
    expect(page.get('[data-test=elsewhere-toggle]').attributes('aria-expanded')).toBe('false')
    expect(page.get('[data-test=elsewhere-panel]').isVisible()).toBe(false)
  })

  // With WhatsApp offered too, a 360x640 or 375x667 phone still pushed Cancel off screen.
  it('lets the steps give way on a short screen', async () => {
    const page = await openConnect()
    expect(page.get('[data-test=connect-steps]').classes()).toContain('short:hidden')
  })

  it('puts Sign out and Cancel before the words that explain them', async () => {
    const page = await openConnect()
    const leave = page.get('[data-test=connect-leave]').element
    const buttons = leave.querySelector('[data-test=sign-out]')
    const note = leave.querySelector('[data-test=leave-note]')
    if (!buttons || !note) throw new Error('the way out lost its buttons or its note')
    expect(buttons.compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})
