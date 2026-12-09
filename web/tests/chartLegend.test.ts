// Chart legends: every chart with more than one thing drawn names each colour or line, and
// tapping a name hides that series (and tapping again brings it back).
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { PeriodTotal } from '@/lib/types'
import ChartLegend from '@/components/charts/ChartLegend.vue'
import PaceChart from '@/components/charts/PaceChart.vue'
import TrendChart from '@/components/charts/TrendChart.vue'
import SpanChart from '@/components/insights/SpanChart.vue'
import SpanWeekdays from '@/components/insights/SpanWeekdays.vue'
import PeriodBars, { type BarSeries } from '@/components/PeriodBars.vue'

function total(period: string, direction: string, amount: number): PeriodTotal {
  return { period, direction, currency: 'IDR', total_minor: amount }
}

const KINDS = [
  { value: 'spending' as const, label: 'Out' },
  { value: 'income' as const, label: 'In' },
  { value: 'both' as const, label: 'Both' },
]

function legendNames(chart: ReturnType<typeof mount>): string[] {
  return chart.findAll('[data-test=chart-legend] button').map((item) => item.text())
}

function seriesShown(chart: ReturnType<typeof mount>): BarSeries[] {
  return chart.findComponent(PeriodBars).props('series') as BarSeries[]
}

describe('a legend item', () => {
  const item = { key: 'income', label: 'In', color: 'teal', mark: 'box' as const }

  it('asks the chart to hide its series when tapped', async () => {
    const legend = mount(ChartLegend, { props: { items: [{ ...item, isHidden: false }] } })
    await legend.get('[data-test=legend-income]').trigger('click')
    expect(legend.emitted('toggle')).toEqual([['income']])
  })

  it('reads as switched off while hidden', () => {
    const legend = mount(ChartLegend, { props: { items: [{ ...item, isHidden: true }] } })
    expect(legend.get('[data-test=legend-income]').attributes('aria-pressed')).toBe('false')
  })
})

describe("Wawasan's chart with both directions", () => {
  const props = {
    totals: [total('2026-11', 'spending', 100), total('2026-11', 'income', 300)],
    periods: ['2026-11'],
    grain: 'month' as const,
    kind: 'both' as const,
    kinds: KINDS,
    currency: 'IDR',
    todayPeriod: '2026-11',
    selected: '',
  }

  it('names each colour with the page’s Out and In', () => {
    const chart = mount(SpanChart, { props })
    expect(legendNames(chart)).toEqual(['Out', 'In'])
  })

  it('hides income when its name is tapped, and shows it again on a second tap', async () => {
    const chart = mount(SpanChart, { props })
    await chart.get('[data-test=legend-income]').trigger('click')
    expect(seriesShown(chart).map((s) => s.isHidden)).toEqual([false, true])
    await chart.get('[data-test=legend-income]').trigger('click')
    expect(seriesShown(chart).map((s) => s.isHidden)).toEqual([false, false])
  })

  it('shows everything again when another kind is picked', async () => {
    const yearAgo = [total('2025-11', 'spending', 80), total('2025-11', 'income', 250)]
    const chart = mount(SpanChart, { props: { ...props, kind: 'spending', yearAgo } })
    await chart.get('[data-test=legend-yearAgo]').trigger('click')
    await chart.setProps({ kind: 'income' })
    expect(seriesShown(chart).map((s) => s.isHidden)).toEqual([false, false])
  })

  it('has no legend with only one thing drawn', () => {
    const chart = mount(SpanChart, { props: { ...props, kind: 'spending' } })
    expect(chart.find('[data-test=chart-legend]').exists()).toBe(false)
  })
})

describe('bars with a series hidden', () => {
  const series = [
    { values: [100], color: 'teal', accent: 'plum' },
    { values: [200], color: 'mint', accent: 'mint', isHidden: true },
  ]

  it('sinks the hidden bars to the baseline', () => {
    const bars = mount(PeriodBars, { props: { periods: ['2026-11'], series } }).findAll('.cs-bar')
    expect(bars[1]?.attributes('style')).toContain('height: 0%')
  })

  it('rescales the bars still shown to fill the height', () => {
    const bars = mount(PeriodBars, { props: { periods: ['2026-11'], series } }).findAll('.cs-bar')
    expect(bars[0]?.attributes('style')).toContain('height: 92.6%') // 100 of 100 × 1.08 headroom
  })

  it('draws every series as a line, not just the first', () => {
    const shown = mount(PeriodBars, { props: { periods: ['2026-11'], series, shape: 'line' } })
    expect(shown.findAll('path[fill=none]')).toHaveLength(2)
  })
})

describe('a business’s weekdays', () => {
  it('names turnover and costs, and hides costs when tapped', async () => {
    const weekdays = [
      { weekday: 1, direction: 'income', currency: 'IDR', total_minor: 500 },
      { weekday: 1, direction: 'spending', currency: 'IDR', total_minor: 200 },
    ]
    const chart = mount(SpanWeekdays, {
      props: { weekdays, direction: 'spending', currency: 'IDR', days: 7, isBusiness: true },
    })
    expect(legendNames(chart)).toEqual(['Turnover', 'Costs'])
    await chart.get('[data-test=legend-costs]').trigger('click')
    expect(seriesShown(chart).map((s) => s.isHidden)).toEqual([false, true])
  })
})

describe('the twelve months on Home', () => {
  it('names the bars and the average, and hides the average when tapped', async () => {
    const chart = mount(TrendChart, {
      props: {
        periods: ['2026-10', '2026-11'],
        series: [{ values: [100, 300], color: 'teal', accent: 'plum' }],
        average: 200,
        seriesLabels: ['Spending'],
        averageLabel: 'average Rp200',
      },
    })
    expect(legendNames(chart)).toEqual(['Spending', 'average Rp200'])
    await chart.get('[data-test=legend-average]').trigger('click')
    expect(chart.findComponent(PeriodBars).props('isAverageHidden')).toBe(true)
  })
})

describe('the month’s pace', () => {
  it('fades out last month’s line when it is hidden', () => {
    const chart = mount(PaceChart, {
      props: { thisMonth: [10, 20], lastMonth: [5, 15, 30], daysInMonth: 30, currency: 'IDR', label: 'pace' },
    })
    expect(chart.get('[data-test=pace-last]').classes()).not.toContain('opacity-0')
    const hidden = mount(PaceChart, {
      props: {
        thisMonth: [10, 20],
        lastMonth: [5, 15, 30],
        daysInMonth: 30,
        currency: 'IDR',
        label: 'pace',
        isLastMonthHidden: true,
      },
    })
    expect(hidden.get('[data-test=pace-last]').classes()).toContain('opacity-0')
  })
})
