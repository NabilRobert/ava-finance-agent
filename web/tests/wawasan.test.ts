// Wawasan's redesigned pieces (boards Wawasan, DesktopWawasan): "Keduanya" sets income against
// spending, each row judged by its own kind, and the Batang/Garis switch.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ChartShapeSwitch from '@/components/charts/ChartShapeSwitch.vue'
import CategoryDonut from '@/components/categories/CategoryDonut.vue'
import CategoryTable from '@/components/insights/CategoryTable.vue'
import SpanCategories from '@/components/insights/SpanCategories.vue'
import { slicesOf } from '@/lib/categories'
import type { CategoryTotal } from '@/lib/types'

function total(category: string, direction: string, amount: number): CategoryTotal {
  return { category, direction, currency: 'IDR', total_minor: amount }
}

const NOW = [total('Makan', 'spending', 300), total('Belanja', 'spending', 100), total('Gaji', 'income', 1600)]
const BEFORE = [total('Makan', 'spending', 800), total('Gaji', 'income', 2000)]

function categories(kind: 'spending' | 'both', hidden = new Set<string>()) {
  return mount(SpanCategories, {
    props: {
      categories: NOW,
      beforeCategories: BEFORE,
      direction: 'spending',
      kind,
      currency: 'IDR',
      focusName: 'Desember 2026',
      focusShort: 'Des',
      compareLabel: 'vs before',
      isBusy: false,
      hidden,
    },
  })
}

describe('Keduanya', () => {
  it('sets everything that came in against everything that went out', () => {
    const totals = categories('both').findComponent(CategoryDonut).props('totals')
    expect([...totals]).toEqual([
      ['Income', 1600],
      ['Spending', 400],
    ])
  })

  it('shows what is left in the middle: income less spending, in ink', () => {
    const donut = categories('both').findComponent(CategoryDonut)
    expect(donut.props('centerAmount')).toBe(1200)
    expect(donut.props('tone')).toBeUndefined()
  })

  it('leaves a hidden kind out of what is left', () => {
    const donut = categories('both', new Set(['Income'])).findComponent(CategoryDonut)
    expect(donut.props('centerAmount')).toBe(-400)
    expect(donut.props('tone')).toBe('neg')
  })

  it('judges each row by its own kind: spending down is good, in green', () => {
    const table = categories('both').findComponent(CategoryTable)
    const spendingRow = table.findAll('button[aria-pressed]').find((row) => row.text().includes('Spending'))!
    expect(spendingRow.find('.text-pos').text()).toContain('50%')
  })

  it('judges each row by its own kind: income down is bad, in red', () => {
    const table = categories('both').findComponent(CategoryTable)
    const incomeRow = table.findAll('button[aria-pressed]').find((row) => row.text().includes('Income'))!
    expect(incomeRow.find('.text-neg').text()).toContain('20%')
  })

  it('keeps the categories when one kind is shown', () => {
    const totals = categories('spending').findComponent(CategoryDonut).props('totals')
    expect([...totals.keys()]).toEqual(['Makan', 'Belanja'])
  })

  it('colours labels that are not categories as asked', () => {
    const [slice] = slicesOf(new Map([['Income', 1]]), new Set(), undefined, { Income: 'var(--color-teal)' })
    expect(slice!.color).toBe('var(--color-teal)')
  })
})

describe('the Batang/Garis switch', () => {
  it('switches the chart to a line', async () => {
    const shown = mount(ChartShapeSwitch, { props: { modelValue: 'bars' as const } })
    await shown.get('[data-test=shape-line]').trigger('click')
    expect(shown.emitted('update:modelValue')).toEqual([['line']])
  })
})
