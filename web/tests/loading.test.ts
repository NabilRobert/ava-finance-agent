// Loading states: what a page shows while its data is on the way. A first visit shows
// placeholders; a switch (a period on Home, a month on Insights) keeps what's shown, faded,
// until the new figures land, and an answer that arrives late never overwrites a newer one.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import * as entries from '@/lib/entries'
import { session } from '@/lib/session'
import type { Business, Entry, EntryList, RangeTotals } from '@/lib/types'
import AskPage from '@/pages/AskPage.vue'
import CategoryDonut from '@/components/categories/CategoryDonut.vue'
import HomeCategories from '@/components/home/HomeCategories.vue'
import HomeFigure from '@/components/home/HomeFigure.vue'
import HomePace from '@/components/home/HomePace.vue'
import MonthCard from '@/components/insights/MonthCard.vue'
import HomePage from '@/pages/HomePage.vue'
import InsightsPage from '@/pages/InsightsPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))
vi.mock('@/lib/entries', async (original) => ({
  ...(await original<typeof import('@/lib/entries')>()),
  loadMonthly: vi.fn(),
  loadRange: vi.fn(),
  loadTotals: vi.fn(),
  loadHighlights: vi.fn(),
}))

const BUSINESS: Business = {
  business_id: 'b1',
  name: 'Warung Contoh',
  business_status: 'approved',
  role: 'owner',
  membership_status: 'approved',
  invites_open: true,
}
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

// jsdom applies no media queries, so "shown on a phone" is: nothing around it is max-md:hidden.
function isHiddenOnPhone(node: Node): boolean {
  for (let box = node.parentElement; box; box = box.parentElement) {
    if (box.classList.contains('max-md:hidden')) return true
  }
  return false
}

describe('Home on a phone', () => {
  it('shows the charts too: where the money went and the month’s pace', async () => {
    vi.mocked(entries.loadRange).mockResolvedValue(listOf('kopi', 35000))
    const page = mount(HomePage, STUBS)
    await flushPromises()
    expect(isHiddenOnPhone(page.findComponent(CategoryDonut).element)).toBe(false)
    expect(isHiddenOnPhone(page.findComponent(HomePace).element)).toBe(false)
    page.unmount()
  })
})

describe("Home's desktop card", () => {
  it("shows spending and what's left as shares of income", async () => {
    vi.mocked(entries.loadRange).mockResolvedValue(listOf('kopi', 35000))
    const page = mount(HomePage, STUBS)
    await flushPromises()
    expect(page.findComponent(MonthCard).props('showShares')).toBe(true)
    page.unmount()
  })
})

describe("Home's big number", () => {
  it('keeps one choice for the phone header and the desktop card', async () => {
    vi.mocked(entries.loadRange).mockResolvedValue(listOf('kopi', 35000))
    const page = mount(HomePage, STUBS)
    await flushPromises()
    await page.getComponent(HomeFigure).get('[data-test=card-spending]').trigger('click')
    expect(page.getComponent(MonthCard).get('[data-test=card-spending]').attributes('aria-checked')).toBe('true')
    await page.getComponent(MonthCard).get('[data-test=card-income]').trigger('click')
    expect(page.getComponent(HomeFigure).get('[data-test=figure-heading]').text()).toContain('income')
    page.unmount()
  })

  it('and the circle’s choice leave each other alone', async () => {
    vi.mocked(entries.loadRange).mockResolvedValue(listOf('kopi', 35000))
    const page = mount(HomePage, STUBS)
    await flushPromises()
    const circle = page.getComponent(HomeCategories)
    await page.getComponent(HomeFigure).get('[data-test=card-income]').trigger('click')
    expect(circle.get('h2').text()).toBe('Where the money went')
    await page.getComponent(HomeFigure).get('[data-test=card-net]').trigger('click')
    await circle.findAll('[role=radio]')[1]!.trigger('click')
    expect(circle.get('h2').text()).toBe('Where it came from')
    expect(page.getComponent(HomeFigure).get('[data-test=figure-heading]').text()).toContain('Left in')
    page.unmount()
  })

  it('is not on the business view, where the circle keeps its switch', async () => {
    vi.mocked(entries.loadRange).mockResolvedValue(listOf('kopi', 35000))
    session.businesses = [BUSINESS]
    session.businessId = BUSINESS.business_id
    const page = mount(HomePage, STUBS)
    await flushPromises()
    const shown = {
      number: page.findComponent(HomeFigure).exists(),
      choices: page.getComponent(HomeCategories).findAll('[role=radio]').length,
    }
    page.unmount()
    Object.assign(session, { businesses: [], businessId: null })
    expect(shown).toEqual({ number: false, choices: 2 })
  })
})

describe('Home with its charts hidden', () => {
  it('hides every chart from its button and remembers it on the next visit', async () => {
    vi.mocked(entries.loadRange).mockResolvedValue(listOf('kopi', 35000))
    const first = mount(HomePage, STUBS)
    await flushPromises()
    await first.get('[data-test=charts-toggle]').trigger('click')
    const hidden = {
      donut: first.findComponent(CategoryDonut).exists(),
      pace: first.findComponent(HomePace).exists(),
      entries: first.text().includes('kopi'),
    }
    first.unmount()
    const again = mount(HomePage, STUBS)
    await flushPromises()
    expect(hidden).toEqual({ donut: false, pace: false, entries: true })
    expect(again.findComponent(CategoryDonut).exists()).toBe(false)
    expect(again.get('[data-test=charts-toggle]').text()).toBe('Show charts')
    await again.get('[data-test=charts-toggle]').trigger('click')
    expect(again.findComponent(HomePace).exists()).toBe(true)
    again.unmount()
    localStorage.clear()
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

describe("Home's pace left open past midnight", () => {
  it('moves on to the new month and loads its days', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
    vi.setSystemTime(new Date(2026, 11, 31, 23, 59))
    vi.mocked(entries.loadTotals).mockResolvedValue({
      grain: 'day',
      periods: [],
      categories: [],
      first_day: null,
    } as RangeTotals)
    const pace = mount(HomePace, { props: { businessId: null, currency: 'IDR' } })
    await flushPromises()
    await vi.advanceTimersByTimeAsync(2 * 60 * 1000)
    await flushPromises()
    const lastLoad = vi.mocked(entries.loadTotals).mock.calls.at(-1)
    expect(lastLoad?.[1]).toEqual({ from: '2026-12-01', to: '2027-01-01' })
    expect(pace.text()).toContain('January')
    pace.unmount()
    vi.useRealTimers()
  })
})
