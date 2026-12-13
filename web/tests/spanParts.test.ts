// Wawasan's span at a glance: the card's change and share kept, the chart's year-ago bars,
// the categories' change colours, the weekdays, and the page loading last year's figures
// when "A year ago" is picked.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as entries from '@/lib/entries'
import type { CategoryTotal, PeriodTotal, RangeTotals } from '@/lib/types'
import CategoryTable from '@/components/insights/CategoryTable.vue'
import SpanChart from '@/components/insights/SpanChart.vue'
import SpanSummary from '@/components/insights/SpanSummary.vue'
import SpanWeekdays from '@/components/insights/SpanWeekdays.vue'
import MonthCard from '@/components/MonthCard.vue'
import InsightsPage from '@/pages/InsightsPage.vue'

vi.mock('@/lib/entries', async (original) => ({
  ...(await original<typeof import('@/lib/entries')>()),
  loadTotals: vi.fn(),
  loadHighlights: vi.fn(),
}))

const KINDS = [{ value: 'spending' as const, label: 'Spending' }]
const NOVEMBER = { name: 'November', spent: 100_000, earned: 1_000_000 }

function spending(period: string, total: number): PeriodTotal {
  return { period, direction: 'spending', currency: 'IDR', total_minor: total }
}

describe('the summary card on Wawasan', () => {
  it('shows spending going up as the bad way, with the span it compares with', async () => {
    const card = mount(MonthCard, { props: { month: 'December', spent: 150_000, earned: 0, previous: NOVEMBER } })
    await card.get('[data-test=card-spending]').trigger('click')
    const notes = card.get('[data-test=card-notes] span')
    expect(notes.text()).toBe('▲ 50% on November')
    expect(notes.classes()).toContain('text-neg-on-brand')
  })

  it('says how much the money left over changed, not a percent across zero', () => {
    const card = mount(MonthCard, { props: { month: 'December', spent: 150_000, earned: 0, previous: NOVEMBER } })
    expect(card.get('[data-test=card-notes]').text()).toContain('▼ Rp1.05m vs November')
  })

  it('names the category that changed most instead of an average per day', () => {
    const row = (category: string, total: number): CategoryTotal => ({
      category,
      direction: 'spending',
      currency: 'IDR',
      total_minor: total,
    })
    const summary = mount(SpanSummary, {
      props: {
        focusName: 'December',
        categories: [row('Makan', 500_000)],
        beforeName: 'November',
        beforeCategories: [row('Makan', 200_000)],
        highlights: null,
        direction: 'spending',
        currency: 'IDR',
        isBusiness: false,
      },
    })
    const tile = summary.get('[data-test=stat-biggest-change]')
    expect(tile.text()).toContain('+Rp300k')
    expect(tile.text()).toContain('Makan')
  })

  it('shows the share of income kept only when asked', () => {
    const props = { month: 'December', spent: 770_000, earned: 1_000_000 }
    expect(mount(MonthCard, { props: { ...props, showKept: true } }).text()).toContain('Kept 23% of income')
    expect(mount(MonthCard, { props }).find('[data-test=card-notes]').exists()).toBe(false)
  })
})

describe('the chart a year on', () => {
  const props = {
    totals: [spending('2026-11', 120_000)],
    periods: ['2026-11'],
    grain: 'month' as const,
    kinds: KINDS,
    currency: 'IDR',
    todayPeriod: '2026-11',
    selected: '',
    yearAgo: [spending('2025-11', 100_000)],
  }

  it("puts last year's bar beside each bar, and the total's change", () => {
    const chart = mount(SpanChart, { props: { ...props, kind: 'spending' } })
    expect(chart.get('[data-test=year-change]').text()).toBe('▲ 20% vs a year ago')
    const bars = chart.findComponent({ name: 'PeriodBars' }).props('series') as { values: number[] }[]
    expect(bars.map((bar) => bar.values)).toEqual([[120_000], [100_000]])
  })

  it('gives the span its total without an average', () => {
    const chart = mount(SpanChart, { props: { ...props, kind: 'spending' } })
    expect(chart.get('[data-test=span-total]').text()).toMatch(/^Total /)
    expect(chart.text()).not.toMatch(/average/i)
  })

  it('leaves last year out when both directions are shown', () => {
    const chart = mount(SpanChart, { props: { ...props, kind: 'both' } })
    expect(chart.find('[data-test=legend-yearAgo]').exists()).toBe(false)
    expect(chart.find('[data-test=year-change]').exists()).toBe(false)
  })
})

describe('the categories against another span', () => {
  it('colours more income green and more spending red', () => {
    const shared = { periodName: 'December', compareLabel: 'vs a year ago', hidden: new Set<string>() }
    const totals = new Map([['Gaji', 120]])
    const previous = new Map([['Gaji', 100]])
    const income = mount(CategoryTable, { props: { ...shared, totals, previous, direction: 'income' } })
    const costs = mount(CategoryTable, { props: { ...shared, totals, previous, direction: 'spending' } })
    expect(income.find('.text-pos').text()).toBe('▲ 20%')
    expect(costs.find('.text-neg').text()).toBe('▲ 20%')
    expect(income.text()).toContain('vs a year ago')
  })
})

describe('money per weekday', () => {
  const weekdays = [
    { weekday: 2, direction: 'income', currency: 'IDR', total_minor: 700_000 },
    { weekday: 2, direction: 'spending', currency: 'IDR', total_minor: 50_000 },
    { weekday: 5, direction: 'spending', currency: 'IDR', total_minor: 90_000 },
  ]

  it('names the day a person spends most on', () => {
    const shown = mount(SpanWeekdays, {
      props: { weekdays, direction: 'spending', currency: 'IDR', isBusiness: false },
    })
    expect(shown.text()).toContain('You spend most on Friday')
  })

  it("names a business's busiest day by turnover, with its share of the turnover", () => {
    const shown = mount(SpanWeekdays, {
      props: { weekdays, direction: 'spending', currency: 'IDR', isBusiness: true },
    })
    expect(shown.text()).toContain('Tuesday')
    expect(shown.text()).toContain('100% of turnover') // all the income came on Tuesday
  })
})

describe('Wawasan compared with a year ago', () => {
  const empty: RangeTotals = { grain: 'month', periods: [], categories: [], first_day: null }

  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(entries.loadTotals).mockResolvedValue(empty)
    vi.mocked(entries.loadHighlights).mockResolvedValue({ counts: [], biggest: [], weekdays: [] })
  })

  it('opens on the whole range, not on the current month', async () => {
    const page = mount(InsightsPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(page.find('[data-test=whole-range]').exists()).toBe(false)
    const calls = vi.mocked(entries.loadTotals).mock.calls
    const chartRange = calls.find((call) => call[2] === 'month')![1]
    const focusRange = calls.find((call) => call[2] === 'year')![1] // the card's: the first of focus and before
    expect(focusRange).toEqual(chartRange)
  })

  it('compares a whole year with the same days of the year before', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-13T12:00:00'))
    const page = mount(InsightsPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    vi.useRealTimers()
    const [, before] = vi.mocked(entries.loadTotals).mock.calls.filter((call) => call[2] === 'year')
    expect(before![1]).toEqual({ from: '2025-01-01', to: '2025-12-13' }) // not the 347 days before
    page.unmount()
  })

  it("loads the chart's span a year earlier once the switch is on", async () => {
    const page = mount(InsightsPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    const before = vi.mocked(entries.loadTotals).mock.calls.length
    const yearAgo = page.findAll('[role=radio]').find((option) => option.text() === 'Year by year')
    await yearAgo!.trigger('click')
    await flushPromises()
    const asked = vi
      .mocked(entries.loadTotals)
      .mock.calls.slice(before)
      .map((call) => call[1])
    const chartRange = vi.mocked(entries.loadTotals).mock.calls[0]![1]
    expect(asked).toContainEqual({
      from: `${Number(chartRange.from.slice(0, 4)) - 1}${chartRange.from.slice(4)}`,
      to: `${Number(chartRange.to.slice(0, 4)) - 1}${chartRange.to.slice(4)}`,
    })
  })
})
