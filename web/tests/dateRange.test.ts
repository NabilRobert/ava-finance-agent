// Picking a span of time: the periods at each grain, the span before one, the quick
// ranges, the address, the calendar's squares, dragging across them, and the picker.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import {
  fittingGrain,
  monthCells,
  periodBounds,
  periodsIn,
  presets,
  previousPeriod,
  previousRange,
  rangeFromQuery,
  type DayRange,
} from '@/lib/dateRange'
import { rangeLabel } from '@/lib/dates'
import RangeGrid from '@/components/range/RangeGrid.vue'
import RangePicker from '@/components/range/RangePicker.vue'

describe('spans of time', () => {
  it('lists the days of a span that crosses a month', () => {
    expect(periodsIn({ from: '2026-10-30', to: '2026-11-02' }, 'day')).toEqual([
      '2026-10-30',
      '2026-10-31',
      '2026-11-01',
      '2026-11-02',
    ])
  })

  it('lists the months and years a span touches', () => {
    expect(periodsIn({ from: '2025-11-15', to: '2026-02-01' }, 'month')).toEqual([
      '2025-11',
      '2025-12',
      '2026-01',
      '2026-02',
    ])
    expect(periodsIn({ from: '2024-06-01', to: '2026-01-01' }, 'year')).toEqual(['2024', '2025', '2026'])
  })

  it('knows how long each month is, leap years too', () => {
    expect(periodBounds('2028-02', 'month')).toEqual({ from: '2028-02-01', to: '2028-02-29' })
  })

  it('compares a span with the same number of days just before it', () => {
    expect(previousRange({ from: '2026-12-01', to: '2026-12-08' })).toEqual({ from: '2026-11-23', to: '2026-11-30' })
    expect(previousPeriod('2026-01', 'month')).toBe('2025-12')
  })

  it('offers quick ranges from today and the oldest entry', () => {
    const quick = Object.fromEntries(presets('2026-12-08', '2024-03-15').map((preset) => [preset.key, preset.range]))
    expect(quick.lastMonth).toEqual({ from: '2026-11-01', to: '2026-11-30' })
    expect(quick.last3).toEqual({ from: '2026-10-01', to: '2026-12-31' })
    expect(quick.lastYear).toEqual({ from: '2025-01-01', to: '2025-12-31' })
    expect(quick.allTime).toEqual({ from: '2024-03-15', to: '2026-12-31' })
  })

  it('picks a grain that keeps the bars readable', () => {
    expect(fittingGrain({ from: '2026-12-01', to: '2026-12-31' })).toBe('day')
    expect(fittingGrain({ from: '2026-01-01', to: '2026-12-31' })).toBe('month')
    expect(fittingGrain({ from: '2019-01-01', to: '2026-12-31' })).toBe('year')
  })

  it('reads a span from the address, and moves a too-long day span to months', () => {
    expect(rangeFromQuery({ from: '2026-12-08', to: '2026-10-01', grain: 'day' })).toEqual({
      range: { from: '2026-10-01', to: '2026-12-08' },
      grain: 'day',
    })
    expect(rangeFromQuery({ from: '2024-01-01', to: '2026-12-08', grain: 'day' })?.grain).toBe('month')
    expect(rangeFromQuery({ from: 'yesterday', to: '2026-12-08' })).toBeNull()
  })

  it('writes both years when a span crosses one', () => {
    expect(rangeLabel('en', '2025-10-01', '2026-12-05')).toBe('1 Oct 2025 – 5 Dec 2026')
  })

  it('names a whole calendar year by the year alone', () => {
    expect(rangeLabel('id', '2026-01-01', '2026-12-31')).toBe('2026')
    expect(rangeLabel('ja', '2026-01-01', '2026-12-31')).toBe('2026年')
  })

  it('names a whole month by the month and year', () => {
    expect(rangeLabel('id', '2026-02-01', '2026-02-28')).toBe('Februari 2026')
    expect(rangeLabel('ja', '2026-12-01', '2026-12-31')).toBe('2026年12月')
  })

  it('keeps the days when a year or month is not whole', () => {
    expect(rangeLabel('en', '2026-01-01', '2026-12-30')).toBe('1 Jan – 30 Dec 2026')
    expect(rangeLabel('en', '2026-12-01', '2026-12-30')).toBe('1–30 December 2026')
  })

  it('lays out a month in whole weeks from Monday', () => {
    const cells = monthCells('2026-12', 'en') // 1 December 2026 is a Tuesday
    expect(cells[0]).toMatchObject({ key: '2026-11-30', isMuted: true })
    expect(cells.length % 7).toBe(0)
  })
})

function grid(range: DayRange | null = null) {
  const cells = monthCells('2026-12', 'en')
  return mount(RangeGrid, { props: { blocks: [{ cells }], columns: 7, label: 'calendar', modelValue: range } })
}

function square(wrapper: ReturnType<typeof grid>, day: string) {
  return wrapper.get(`[data-key="${day}"]`)
}

describe('dragging across the calendar', () => {
  it('picks the days from where a drag starts to where it ends', async () => {
    const calendar = grid()
    await square(calendar, '2026-12-03').trigger('pointerdown')
    await square(calendar, '2026-12-09').trigger('pointerenter')
    await square(calendar, '2026-12-09').trigger('pointerup')
    expect(calendar.emitted('update:modelValue')?.at(-1)).toEqual([{ from: '2026-12-03', to: '2026-12-09' }])
  })

  it('also picks with a tap on the start and a tap on the end, backwards too', async () => {
    const calendar = grid()
    await square(calendar, '2026-12-20').trigger('pointerdown')
    await square(calendar, '2026-12-20').trigger('pointerup')
    expect(calendar.emitted('update:modelValue')).toBeUndefined()
    await square(calendar, '2026-12-05').trigger('pointerdown')
    expect(calendar.emitted('update:modelValue')?.at(-1)).toEqual([{ from: '2026-12-05', to: '2026-12-20' }])
  })
})

describe('the span picker', () => {
  it('takes a quick range with the grain that suits it', async () => {
    const picker = mount(RangePicker, {
      props: { today: '2026-12-08', firstDay: null, range: { from: '2026-01-01', to: '2026-12-31' }, grain: 'month' },
    })
    await picker.get('[data-test=range-picker]').trigger('click')
    await picker.get('[data-preset=lastMonth]').trigger('click')
    expect(picker.emitted('update:range')?.at(-1)).toEqual([{ from: '2026-11-01', to: '2026-11-30' }])
    expect(picker.emitted('update:grain')?.at(-1)).toEqual(['day'])
  })
})
