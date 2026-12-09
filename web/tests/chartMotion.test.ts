// Charts move to a new state instead of jumping (chart-motion.css): a hidden category's slice
// stays on the ring at no width, so it can shrink away and grow back; a changed amount keeps
// its digits, so each rolls to its new value; the Batang/Garis thumb slides to the pick.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ChartShapeSwitch from '@/components/charts/ChartShapeSwitch.vue'
import CategoryDonut from '@/components/CategoryDonut.vue'
import OdometerAmount from '@/components/OdometerAmount.vue'

const TOTALS = new Map([
  ['Makan', 600],
  ['Belanja', 300],
  ['Transport', 100],
])

function donut(hidden: Set<string> = new Set()) {
  return mount(CategoryDonut, { props: { totals: TOTALS, centerLabel: 'Total', hidden } })
}

function slice(shown: ReturnType<typeof donut>, index: number): HTMLElement {
  return shown.findAll('.dn-seg')[index]!.element as HTMLElement
}

describe('a category hidden on the donut', () => {
  it('keeps its slice on the ring, invisible and at no width', () => {
    const shown = donut(new Set(['Makan']))
    expect(shown.findAll('.dn-seg')).toHaveLength(3)
    expect(slice(shown, 0).style.opacity).toBe('0')
    expect(slice(shown, 0).style.strokeDasharray).toBe('0.01 99.99')
  })

  it('lets the others close the ring', () => {
    const shown = donut(new Set(['Makan']))
    expect(slice(shown, 1).style.opacity).toBe('1')
    expect(slice(shown, 1).style.strokeDashoffset).toBe('-1.625')
  })

  it('keeps the same slice when hidden, so it can shrink rather than vanish', async () => {
    const shown = donut()
    const before = slice(shown, 0)
    await shown.setProps({ hidden: new Set(['Makan']) })
    expect(slice(shown, 0)).toBe(before)
  })
})

describe('an amount that changes', () => {
  it('keeps each digit in place, so it rolls to the new value', async () => {
    const shown = mount(OdometerAmount, { props: { text: 'Rp120' } })
    const firstDigit = shown.find('.odo-d').element
    await shown.setProps({ text: 'Rp980' })
    expect(shown.find('.odo-d').element).toBe(firstDigit)
    expect((firstDigit as HTMLElement).style.getPropertyValue('--v')).toBe('9')
  })
})

describe('the Batang/Garis thumb', () => {
  it('slides under the shape picked', () => {
    const shown = mount(ChartShapeSwitch, { props: { modelValue: 'line' as const } })
    expect(shown.get('.cs-thumb').attributes('style')).toContain('translateX(36px)')
  })
})
