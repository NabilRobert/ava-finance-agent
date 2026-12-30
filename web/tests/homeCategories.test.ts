// Home's circle (HomeCategories.vue): spending or income by category, picked on its own
// switch, with what's hidden kept apart for each, and a line where there is nothing to draw.
import { mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import HomeCategories from '@/components/home/HomeCategories.vue'
import type { Entry } from '@/lib/types'

let count = 0
function entry(direction: Entry['direction'], category: string, amount: number, currency = 'IDR'): Entry {
  return {
    entry_id: `entry-${++count}`,
    transaction_name: category,
    amount_minor: amount,
    currency,
    occurred_on: '2026-12-01',
    direction,
    category,
  }
}
// Both directions have a Lainnya: the same name must not be hidden in both.
const ENTRIES = [
  entry('spending', 'Makan', 300_000),
  entry('spending', 'Lainnya', 100_000),
  entry('income', 'Gaji', 9_000_000),
  entry('income', 'Lainnya', 1_000_000),
]

const show = (entries: Entry[] | null = ENTRIES, currency = 'IDR') =>
  mount(HomeCategories, { props: { entries, currency } })
const pick = (circle: VueWrapper, name: 'Out' | 'In') =>
  circle
    .findAll('[role=radio]')
    .find((choice) => choice.text() === name)!
    .trigger('click')
const legendRow = (circle: VueWrapper, name: string) =>
  circle.findAll('li button').find((row) => row.text().includes(name))
const middleOf = (circle: VueWrapper): string => circle.get('.dn-label').text()
const amountOf = (circle: VueWrapper): string => circle.get('[data-test=donut-amount] .sr-only').text()

describe("Home's circle", () => {
  it('opens on spending', () => {
    const circle = show()
    expect(circle.get('h2').text()).toBe('Where the money went')
    expect(legendRow(circle, 'Makan')?.text()).toContain('Rp300.000')
    expect(legendRow(circle, 'Gaji')).toBeUndefined()
    expect(middleOf(circle)).toContain('Out')
    expect(circle.get('[data-test=donut-amount]').classes()).toContain('text-neg')
  })

  it('shows income by category, with the heading, middle and colour to match', async () => {
    const circle = show()
    const spent = amountOf(circle)
    await pick(circle, 'In')
    expect(circle.get('h2').text()).toBe('Where it came from')
    expect(legendRow(circle, 'Gaji')?.text()).toContain('90%')
    expect(legendRow(circle, 'Makan')).toBeUndefined()
    expect(middleOf(circle)).toContain('In')
    expect(amountOf(circle)).not.toBe(spent)
    expect(circle.get('[data-test=donut-amount]').classes()).toContain('text-pos')
  })

  it('keeps a category hidden in spending showing in income', async () => {
    const circle = show()
    await legendRow(circle, 'Lainnya')!.trigger('click')
    expect(middleOf(circle)).toContain('Selected')
    await pick(circle, 'In')
    expect(legendRow(circle, 'Lainnya')!.attributes('aria-pressed')).toBe('true')
    expect(middleOf(circle)).toContain('In')
    expect(circle.find('[data-test=categories-show-all]').exists()).toBe(false)
    await pick(circle, 'Out')
    expect(legendRow(circle, 'Lainnya')!.attributes('aria-pressed')).toBe('false')
  })

  it('shows every category of the choice again with Show all', async () => {
    const circle = show()
    await legendRow(circle, 'Lainnya')!.trigger('click')
    await circle.get('[data-test=categories-show-all]').trigger('click')
    expect(legendRow(circle, 'Lainnya')!.attributes('aria-pressed')).toBe('true')
    expect(middleOf(circle)).toContain('Out')
  })

  it('says there is no income instead of drawing an empty circle', async () => {
    const circle = show(ENTRIES.filter((each) => each.direction === 'spending'))
    await pick(circle, 'In')
    expect(circle.get('[data-test=categories-empty]').text()).toBe('No income in this period yet.')
    expect(circle.find('svg').exists()).toBe(false)
  })

  it('says there is no spending when only income came in', () => {
    const circle = show(ENTRIES.filter((each) => each.direction === 'income'))
    expect(circle.get('[data-test=categories-empty]').text()).toBe('No spending in this period yet.')
  })

  it('names the currency when the income is in the other one', async () => {
    const circle = show([...ENTRIES, entry('spending', 'Makan', 1_200, 'JPY')], 'JPY')
    await pick(circle, 'In')
    expect(circle.get('[data-test=categories-empty]').text()).toBe('No income in ¥ in this period yet.')
  })

  it('waits with a placeholder, not an empty line, while the period loads', () => {
    const circle = show(null)
    expect(circle.find('[data-test=categories-empty]').exists()).toBe(false)
    expect(circle.find('[data-test=donut-placeholder]').exists()).toBe(true)
  })
})
