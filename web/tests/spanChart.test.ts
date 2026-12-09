// Wawasan's chart loads a new span or grain quietly: what it shows stays until the new
// figures arrive, then the periods, the grain and the totals change together, so the bars
// move to the new periods instead of the page emptying.
import { flushPromises } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import * as entries from '@/lib/entries'
import { useSpanChart } from '@/lib/spanChart'
import type { RangeTotals } from '@/lib/types'

function totals(firstDay: string): RangeTotals {
  return { first_day: firstDay, periods: [] } as unknown as RangeTotals
}

describe("Wawasan's chart, changing grain", () => {
  it('keeps the months shown until the years have arrived, then shows the years', async () => {
    let arrive: (value: RangeTotals) => void = () => undefined
    const load = vi.spyOn(entries, 'loadTotals')
    load.mockResolvedValueOnce(totals('months'))
    const range = ref({ from: '2026-01-01', to: '2026-12-31' })
    const grain = ref<'month' | 'year'>('month')
    const chart = useSpanChart({ range, grain, isYearAgo: () => false, businessId: () => null })
    await chart.load()
    expect(chart.periods.value).toHaveLength(12)

    load.mockReturnValueOnce(new Promise((resolve) => (arrive = resolve)))
    range.value = { from: '2022-01-01', to: '2026-12-31' }
    grain.value = 'year'
    const loading = chart.load()
    await flushPromises()
    expect(chart.isLoading.value).toBe(true)
    expect(chart.periods.value).toHaveLength(12)
    expect(chart.totals.value?.first_day).toBe('months')

    arrive(totals('years'))
    await loading
    expect(chart.periods.value).toEqual(['2022', '2023', '2024', '2025', '2026'])
    expect(chart.grain.value).toBe('year')
    expect(chart.totals.value?.first_day).toBe('years')
    load.mockRestore()
  })
})
