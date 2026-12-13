// Wawasan's chart switches grain from its own Hari/Bulan/Tahun (asked for after the boards):
// the span moves so the bars read at the grain picked, by year most of all, where the years
// sit side by side from the first entry on.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import SpanChart from '@/components/insights/SpanChart.vue'
import { rangeForGrain, wholePeriodOf } from '@/lib/dateRange'

const TODAY = '2026-12-09'
const FIRST_DAY = '2022-03-14'
const LAST_12 = { from: '2026-01-01', to: '2026-12-31' }

describe('the span for a grain', () => {
  it('by year, reaches back to the first entry when the span is within one year', () => {
    expect(rangeForGrain(LAST_12, 'year', TODAY, FIRST_DAY)).toEqual({ from: FIRST_DAY, to: '2026-12-31' })
  })

  it('by year, keeps a span that already crosses years', () => {
    const twoYears = { from: '2025-01-01', to: '2026-12-31' }
    expect(rangeForGrain(twoYears, 'year', TODAY, FIRST_DAY)).toEqual(twoYears)
  })

  it('by month, comes back to the last 12 months from all time', () => {
    const allTime = { from: FIRST_DAY, to: '2026-12-31' }
    expect(rangeForGrain(allTime, 'month', TODAY, FIRST_DAY)).toEqual({ from: '2026-01-01', to: '2026-12-31' })
  })

  it('by month, widens a span shorter than a year to every month of the last 12', () => {
    const december = { from: '2026-12-01', to: '2026-12-31' }
    expect(rangeForGrain(december, 'month', TODAY, FIRST_DAY)).toEqual(LAST_12)
  })

  it('by month, keeps a span of a year or more', () => {
    const twoYears = { from: '2025-01-01', to: '2026-12-31' }
    expect(rangeForGrain(twoYears, 'month', TODAY, FIRST_DAY)).toEqual(twoYears)
  })

  it('by day, narrows a long span to this month', () => {
    expect(rangeForGrain(LAST_12, 'day', TODAY, FIRST_DAY)).toEqual({ from: '2026-12-01', to: '2026-12-31' })
  })
})

describe('a span that is one whole year or month', () => {
  it('is that year or month', () => {
    expect(wholePeriodOf({ from: '2026-01-01', to: '2026-12-31' })).toEqual({ key: '2026', grain: 'year' })
    expect(wholePeriodOf({ from: '2026-02-01', to: '2026-02-28' })).toEqual({ key: '2026-02', grain: 'month' })
  })

  it('is neither when it starts or ends mid-way', () => {
    expect(wholePeriodOf({ from: '2026-01-19', to: '2026-12-31' })).toBeNull()
    expect(wholePeriodOf({ from: '2026-02-01', to: '2026-02-27' })).toBeNull()
  })
})

describe("the chart's grain switch", () => {
  it('asks the page for years', async () => {
    const shown = mount(SpanChart, {
      props: {
        totals: [],
        periods: ['2026-01'],
        grain: 'month' as const,
        kind: 'spending' as const,
        kinds: [{ value: 'spending' as const, label: 'Spending' }],
        currency: 'IDR',
        todayPeriod: '2026-12',
        selected: '',
      },
    })
    const year = shown
      .get('[data-test=chart-grain]')
      .findAll('[role=radio]')
      .find((radio) => radio.text() === 'Year')!
    await year.trigger('click')
    expect(shown.emitted('pick-grain')).toEqual([['year']])
  })
})
