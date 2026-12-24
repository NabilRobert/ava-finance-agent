// Connect Telegram without the app on this computer (bug 113): a QR code of the one-time
// link, Copy link, Telegram Web, and the message the link would send, to type there.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ConnectElsewhere from '@/components/signin/ConnectElsewhere.vue'
import QrCode from '@/components/ui/QrCode.vue'
import emailEn from '@/i18n/en/email'
import emailId from '@/i18n/id/email'
import emailJa from '@/i18n/ja/email'
import * as screen from '@/lib/screen'

const LINK = 'https://t.me/ava_bot?start=connect_abc123'
const writeText = vi.fn()

beforeEach(() => {
  vi.clearAllMocks()
  writeText.mockResolvedValue(undefined)
  Object.assign(navigator, { clipboard: { writeText } })
})
afterEach(() => vi.restoreAllMocks())

// Opened, as a person without Telegram here opens it; `isOpen: false` leaves it folded.
async function openElsewhere(url = LINK, { isOpen = true } = {}): Promise<VueWrapper> {
  const part = mount(ConnectElsewhere, { props: { url }, attachTo: document.body })
  if (isOpen) await part.get('[data-test=elsewhere-toggle]').trigger('click')
  await flushPromises()
  return part
}

describe('connecting Telegram from a computer without the app', () => {
  // Bug 115: open, they pushed Sign out and Cancel below the fold on most screens.
  it('starts folded, with no QR code drawn, until asked', async () => {
    const part = await openElsewhere(LINK, { isOpen: false })
    const toggle = part.get('[data-test=elsewhere-toggle]')
    expect(toggle.text()).toContain('No Telegram on this device?')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(toggle.attributes('aria-controls')).toBe(part.get('[data-test=elsewhere-panel]').attributes('id'))
    expect(part.get('[data-test=elsewhere-panel]').isVisible()).toBe(false)
    // Its <img> comes only once the library has loaded, so the component itself is checked.
    expect(part.findComponent(QrCode).exists()).toBe(false)
    await toggle.trigger('click')
    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(part.get('[data-test=elsewhere-panel]').isVisible()).toBe(true)
  })

  it('says what to do without Telegram here', async () => {
    const part = await openElsewhere()
    expect(part.text()).toContain('No Telegram on this computer? Open the link on your phone, or scan the code.')
  })

  it('draws the link as a QR code in the page', async () => {
    const part = await openElsewhere()
    await vi.waitFor(() => expect(part.find('[data-test=qr-code]').exists()).toBe(true))
    const source = decodeURIComponent(part.get('[data-test=qr-code]').attributes('src') ?? '')
    expect(source.startsWith('data:image/svg+xml')).toBe(true) // drawn here, never fetched
  })

  it('redraws the QR code for a new link', async () => {
    const part = await openElsewhere()
    await vi.waitFor(() => expect(part.find('[data-test=qr-code]').exists()).toBe(true))
    const first = part.get('[data-test=qr-code]').attributes('src')
    await part.setProps({ url: 'https://t.me/ava_bot?start=connect_zzz999' })
    await vi.waitFor(() => expect(part.get('[data-test=qr-code]').attributes('src')).not.toBe(first))
  })

  it('shows no QR code on a phone, which opens the link itself', async () => {
    vi.spyOn(screen, 'isPhoneScreen').mockReturnValue(true)
    const part = await openElsewhere()
    expect(part.find('[data-test=qr-code]').exists()).toBe(false)
  })

  it('copies the link', async () => {
    const part = await openElsewhere()
    await part.get('[data-test=copy-link]').trigger('click')
    await flushPromises()
    expect(writeText).toHaveBeenCalledWith(LINK)
    expect(part.get('[data-test=copy-link]').text()).toContain('Copied')
  })

  it('opens the chat in Telegram Web with the start payload, all encoded', async () => {
    const part = await openElsewhere()
    const href = part.get('[data-test=telegram-web]').attributes('href') ?? ''
    expect(href).toBe(
      'https://web.telegram.org/a/#?tgaddr=' + encodeURIComponent('tg://resolve?domain=ava_bot&start=connect_abc123'),
    )
  })

  it('gives the message the link would send, with the bot to send it to', async () => {
    const part = await openElsewhere()
    expect(part.get('[data-test=start-message]').text()).toBe('/start connect_abc123')
    expect(part.text()).toContain('Open @ava_bot and send')
    await part.get('[data-test=copy-message]').trigger('click')
    expect(writeText).toHaveBeenCalledWith('/start connect_abc123')
  })

  it('has the same words in every language', () => {
    const keys = [emailId, emailEn, emailJa].map((words) => Object.keys(words.email.connect.elsewhere).sort())
    expect(keys[0]).toEqual(keys[1])
    expect(keys[2]).toEqual(keys[1])
  })
})
