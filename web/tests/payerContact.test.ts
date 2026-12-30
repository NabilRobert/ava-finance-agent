// How the admin reaches a payer in Pembayaran (D153): the number they gave, WhatsApp and
// Salin, or that there is none. Every number is made up.
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import PaymentCard from '@/components/payments/PaymentCard.vue'
import type { PaymentItem } from '@/lib/payments'
import { requestIn } from './planFixtures'

const NUMBER = '+447700900123'

function cardFor(contactNumber: string | null) {
  const item: PaymentItem = {
    request: requestIn('proof_sent'),
    tag: 'Y-7Q2',
    display_name: 'Contoh Orang',
    yosan_username: null,
    telegram_username: null,
    contact_number: contactNumber,
    channel: 'web',
    plan_now: 'pribadi',
    proofs: [],
    ends_on_if_approved: null,
    standing: null,
  }
  return mount(PaymentCard, { props: { item, busy: false } })
}

describe("a payer's contact number", () => {
  it('opens the admin’s own WhatsApp on that number, in a new tab', () => {
    const link = cardFor(NUMBER).get('[data-test=payer-whatsapp]')
    expect(link.attributes('href')).toBe('https://wa.me/447700900123')
    expect(link.attributes('target')).toBe('_blank')
    expect(link.attributes('rel')).toBe('noopener noreferrer')
  })

  it('shows and copies the whole number', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText } })
    const card = cardFor(NUMBER)
    expect(card.get('[data-test=payer-number]').text()).toBe(NUMBER)
    await card.get('[data-test=copy]').trigger('click')
    expect(writeText).toHaveBeenCalledWith(NUMBER)
  })

  it('says there is none for someone who paid before it was asked', () => {
    const card = cardFor(null)
    expect(card.get('[data-test=payer-no-number]').text()).toBe('No number yet')
    expect(card.find('[data-test=payer-whatsapp]').exists()).toBe(false)
  })
})
