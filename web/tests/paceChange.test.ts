// Home's pace (board Desktop): this month so far against last month by the same day, as a
// percent change under the sentence; none when last month had nothing by then.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import HomePace from '@/components/home/HomePace.vue'
import * as entries from '@/lib/entries'
import type { PeriodTotal, RangeTotals } from '@/lib/types'

vi.mock('@/lib/entries', async (original) => ({
  ...(await original<typeof import('@/lib/entries')>()),
  loadTotals: vi.fn(),
}))

afterEach(() => vi.useRealTimers())

const spent = (period: string, total_minor: number): PeriodTotal => ({
  period,
  direction: 'spending',
  currency: 'IDR',
  total_minor,
})

async function paceWith(periods: PeriodTotal[]) {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 11, 10, 12, 0))
  vi.mocked(entries.loadTotals).mockResolvedValue({
    grain: 'day',
    periods,
    categories: [],
    first_day: null,
  } as RangeTotals)
  const pace = mount(HomePace, { props: { businessId: null, currency: 'IDR' } })
  await flushPromises()
  return pace
}

it('says the change against the same day of last month', async () => {
  const pace = await paceWith([spent('2026-11-05', 200_000), spent('2026-12-03', 150_000)])
  expect(pace.get('[data-test=pace-change]').text()).toBe('−25% against the same day in November.')
})

it('says no change when last month had nothing by then', async () => {
  const pace = await paceWith([spent('2026-11-20', 200_000), spent('2026-12-03', 150_000)])
  expect(pace.find('[data-test=pace-change]').exists()).toBe(false)
})
