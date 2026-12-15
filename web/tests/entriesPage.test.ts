// Catatan keeps its rows in place while a new filter loads, dimmed, rather than turning them
// to placeholders and back: the page never looks reloaded. Only the first visit shows the
// placeholders.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { Entry, EntryList } from '@/lib/types'
import RangePicker from '@/components/range/RangePicker.vue'
import EntriesPage from '@/pages/EntriesPage.vue'

const KOPI = {
  entry_id: 'e1',
  transaction_name: 'kopi susu',
  amount_minor: 35_000,
  currency: 'IDR',
  direction: 'spending',
  category: 'Makan',
  occurred_on: '2026-12-09',
  receipts: [],
} as unknown as Entry

const LIST: EntryList = { entries: [KOPI], totals_minor_units: { spending: { IDR: 35_000 } }, is_truncated: false }

afterEach(() => vi.restoreAllMocks())

describe('Catatan, changing a filter', () => {
  it('keeps the rows shown, dimmed, until the new ones arrive', async () => {
    const getJson = vi.spyOn(api, 'getJson').mockResolvedValue(LIST)
    const page = mount(EntriesPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    getJson.mockReturnValue(new Promise(() => {}))
    const income = page.findAll('[role=radio]').find((radio) => radio.text() === 'Income')!
    await income.trigger('click')
    const table = page.get('[role=table]')
    expect(table.text()).toContain('kopi susu')
    expect(table.find('[aria-hidden=true] .size-8').exists()).toBe(false)
    expect(page.find('.refreshing').exists()).toBe(true)
  })
})

describe('Catatan, left open past midnight', () => {
  afterEach(() => vi.useRealTimers())

  it('offers the new day as today once midnight passes', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
    vi.setSystemTime(new Date(2026, 11, 14, 23, 59))
    vi.spyOn(api, 'getJson').mockResolvedValue(LIST)
    const page = mount(EntriesPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    await vi.advanceTimersByTimeAsync(2 * 60 * 1000)
    await flushPromises()
    expect(page.getComponent(RangePicker).props('today')).toBe('2026-12-15')
  })
})
