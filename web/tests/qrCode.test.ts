// QrCode: a scannable picture of the text it's given, redrawn when the text changes, and
// never put into the page as HTML.
import { flushPromises, mount } from '@vue/test-utils'
import QRCode from 'qrcode'
import { describe, expect, it } from 'vitest'
import QrCode from '@/components/ui/QrCode.vue'

const LINK = 'https://wa.me/628000000001?text=HUBUNGKAN%20482913'

function decodedSvg(source: string): string {
  return decodeURIComponent(source.split(',')[1] ?? '')
}

describe('QrCode', () => {
  it('draws the text it is given as an SVG picture', async () => {
    const view = mount(QrCode, { props: { text: LINK, label: 'Open WhatsApp' } })
    await flushPromises()
    const expected = await QRCode.toString(LINK, { type: 'svg', margin: 1 })
    expect(decodedSvg(view.get('img').attributes('src') ?? '')).toBe(expected)
    expect(view.get('img').attributes('alt')).toBe('Open WhatsApp')
  })

  it('draws it again when the text changes', async () => {
    const view = mount(QrCode, { props: { text: LINK, label: 'Open WhatsApp' } })
    await flushPromises()
    const before = view.get('img').attributes('src')
    await view.setProps({ text: `${LINK}1` })
    await flushPromises()
    expect(view.get('img').attributes('src')).not.toBe(before)
  })
})
