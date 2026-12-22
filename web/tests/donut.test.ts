// The donut's middle (CategoryDonut.vue): the total and its label fit inside the hole at
// any length, so on a phone a long amount never runs over the ring.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import CategoryDonut from '@/components/categories/CategoryDonut.vue'

function amountFontPx(total: number, currency: string, compact: boolean): number {
  const donut = mount(CategoryDonut, {
    props: { totals: new Map([['Makan', total]]), centerLabel: 'Pengeluaran', currency, compact },
  })
  const amount = donut.find('[data-test=donut-amount]')
  return Number.parseFloat((amount.element as HTMLElement).style.fontSize)
}

describe('the donut on a phone', () => {
  it('shrinks a long amount to fit inside the ring', () => {
    // "¥1,234,567": ten characters across a 128px circle's 76px hole.
    expect(amountFontPx(1_234_567, 'JPY', true)).toBeLessThan(12)
  })

  it('keeps a short amount at its full size', () => {
    expect(amountFontPx(500, 'IDR', true)).toBe(14) // "Rp500"
  })
})

describe('the donut on a wide screen', () => {
  it('has room for a long amount at a larger size than on a phone', () => {
    expect(amountFontPx(1_234_567, 'JPY', false)).toBeGreaterThan(amountFontPx(1_234_567, 'JPY', true))
  })
})
