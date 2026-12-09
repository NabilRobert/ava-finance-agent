// Loading states: what a page shows while its data is on the way. A first visit shows
// placeholders; a switch (a period on Home, a month on Insights) keeps what's shown, faded,
// until the new figures land, and an answer that arrives late never overwrites a newer one.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import * as entries from '@/lib/entries'
import type { Entry, EntryList, RangeTotals } from '@/lib/types'
import AskPage from '@/pages/AskPage.vue'
import HomePage from '@/pages/HomePage.vue'
import InsightsPage from '@/pages/InsightsPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))
vi.mock('@/lib/entries', async (original) => ({
  ...(await original<typeof import('@/lib/entries')>()),
  loadEntries: vi.fn(),
  loadMonthly: vi.fn(),
  loadRange: vi.fn(),
  loadTotals: vi.fn(),
  loadHighlights: vi.fn(),
}))

const STUBS = { global: { stubs: { RouterLink: true } } }

function later<T>(): { promise: Promise<T>; resolve: (value: T) => void } {
  let resolve: (value: T) => void = () => undefined
  const promise = new Promise<T>((done) => (resolve = done))
  return { promise, resolve }
}

function totalsOf(category: string, amount: number): RangeTotals {
  return {
    grain: 'month',
    periods: [{ period: '2026-12', direction: 'spending', currency: 'IDR', total_minor: amount }],
    categories: [{ category, direction: 'spending', currency: 'IDR', total_minor: amount }],
    first_day: '2026-01-01',
  }
}

function listOf(name: string, amount: number): EntryList {
  const entry: Entry = {
    entry_id: name,
    transaction_name: name,
    amount_minor: amount,
    currency: 'IDR',
    occurred_on: '2026-12-01',
    direction: 'spending',
    category: 'Makan',
  }
  return { entries: [entry], totals_minor_units: { spending: { IDR: amount } }, is_truncated: false }
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(entries.loadMonthly).mockResolvedValue({ since: '2026-01', months: [] })
  vi.mocked(entries.loadHighlights).mockResolvedValue({ counts: [], biggest: [], weekdays: [] })
})

describe('Ask while its thread loads', () => {
  it('shows the thread placeholder, not the welcome, until the thread arrives', async () => {
    const thread = later<{ messages: never[] }>()
    vi.mocked(api.getJson).mockReturnValue(thread.promise)
    const page = mount(AskPage, STUBS)
    expect(page.find('[data-test=chat-placeholder]').exists()).toBe(true) // from the first render on
    await flushPromises()
    expect(page.find('[data-test=chat-placeholder]').exists()).toBe(true)
    expect(page.text()).not.toContain('Ask anything about your money.')
    thread.resolve({ messages: [] })
    await flushPromises()
    expect(page.find('[data-test=chat-placeholder]').exists()).toBe(false)
    expect(page.text()).toContain('Ask anything about your money.')
    page.unmount()
  })
})

describe('Home when the period changes', () => {
  it("keeps the shown period's entries, faded, until the new period's land", async () => {
    vi.mocked(entries.loadRange).mockResolvedValue(listOf('kopi', 35000))
    const page = mount(HomePage, STUBS)
    await flushPromises()
    const lastMonth = later<EntryList>()
    vi.mocked(entries.loadRange).mockReturnValueOnce(lastMonth.promise)
    await page
      .findAll('button')
      .find((button) => button.text() === 'Last month')!
      .trigger('click')
    expect(page.text()).toContain('kopi')
    expect(page.find('.refreshing').exists()).toBe(true)
    expect(page.find('[data-test=donut-placeholder]').exists()).toBe(false)
    lastMonth.resolve(listOf('bakso', 20000))
    await flushPromises()
    expect(page.text()).toContain('bakso')
    expect(page.find('.refreshing').exists()).toBe(false)
    page.unmount()
  })

  it("never lets an older period's late answer replace the newest one's", async () => {
    vi.mocked(entries.loadRange).mockResolvedValue(listOf('kopi', 35000))
    const page = mount(HomePage, STUBS)
    await flushPromises()
    const lastMonth = later<EntryList>()
    vi.mocked(entries.loadRange).mockReturnValueOnce(lastMonth.promise)
    vi.mocked(entries.loadRange).mockResolvedValueOnce(listOf('sewa', 900000))
    const buttons = page.findAll('button')
    await buttons.find((button) => button.text() === 'Last month')!.trigger('click')
    await buttons.find((button) => button.text() === '3 months')!.trigger('click')
    await flushPromises()
    lastMonth.resolve(listOf('bakso', 20000))
    await flushPromises()
    expect(page.text()).toContain('sewa')
    expect(page.text()).not.toContain('bakso')
    page.unmount()
  })
})

describe('Insights when another bar is picked', () => {
  it('keeps the shown categories, faded, instead of a placeholder', async () => {
    vi.mocked(entries.loadTotals).mockResolvedValue(totalsOf('Makan', 35000))
    const page = mount(InsightsPage, STUBS)
    await flushPromises()
    const november = later<RangeTotals>()
    vi.mocked(entries.loadTotals).mockReturnValue(november.promise)
    page.findComponent({ name: 'PeriodBars' }).vm.$emit('update:selected', '2026-11')
    await flushPromises()
    expect(page.find('[data-test=donut-placeholder]').exists()).toBe(false)
    expect(page.find('section.refreshing').exists()).toBe(true)
    november.resolve(totalsOf('Transport', 20000))
    await flushPromises()
    expect(page.find('section.refreshing').exists()).toBe(false)
    page.unmount()
  })
})
