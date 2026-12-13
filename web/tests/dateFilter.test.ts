// Catatan's Date header: newest or oldest first, and the span itself, From and To. The span
// is the page's own, so changing it loads that span from Yosan; a To before From moves the
// other end with it.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { inOrder } from '@/lib/columnFilters'
import type { Entry, EntryList } from '@/lib/types'
import DateFilter from '@/components/entries/DateFilter.vue'
import EntriesPage from '@/pages/EntriesPage.vue'

function entry(name: string, day: string): Entry {
  return {
    entry_id: name,
    transaction_name: name,
    amount_minor: 10_000,
    currency: 'IDR',
    direction: 'spending',
    category: 'Makan',
    occurred_on: day,
    receipts: [],
  } as unknown as Entry
}

const NEWEST_FIRST = [entry('kopi', '2026-12-09'), entry('bakso', '2026-12-05'), entry('ojek', '2026-12-01')]
const DECEMBER = { from: '2026-12-01', to: '2026-12-31' }

describe('the date order', () => {
  it('turns the newest-first list round for oldest first', () => {
    expect(inOrder(NEWEST_FIRST, 'oldest', 'IDR').map((each) => each.transaction_name)).toEqual([
      'ojek',
      'bakso',
      'kopi',
    ])
  })
})

describe('the Date header’s span', () => {
  async function pickIn(bound: 'from' | 'to', day: string) {
    const header = mount(DateFilter, {
      props: { column: 'Date', range: DECEMBER, order: 'newest' },
      global: { stubs: { teleport: true } },
    })
    await header.get('[data-test=column-filter]').trigger('click')
    await header.get(`[data-test=date-${bound}]`).setValue(day)
    return header.emitted('update:range')!.at(-1)![0]
  }

  it('moves one end of the span', async () => {
    expect(await pickIn('from', '2026-11-15')).toEqual({ from: '2026-11-15', to: '2026-12-31' })
  })

  it('moves the other end along when From passes To', async () => {
    expect(await pickIn('from', '2027-01-10')).toEqual({ from: '2027-01-10', to: '2027-01-10' })
  })

  it('moves the other end along when To comes before From', async () => {
    expect(await pickIn('to', '2026-11-20')).toEqual({ from: '2026-11-20', to: '2026-11-20' })
  })
})

describe('Catatan, by date', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  async function page() {
    const list: EntryList = { entries: NEWEST_FIRST, totals_minor_units: {}, is_truncated: false }
    const getJson = vi.spyOn(api, 'getJson').mockResolvedValue(list)
    const shown = mount(EntriesPage, { global: { stubs: { RouterLink: true, teleport: true } } })
    await flushPromises()
    await shown.get('[role=table]').get("[aria-label='Filter by Date']").trigger('click')
    return { shown, getJson }
  }

  it('lists the oldest first when asked', async () => {
    const { shown } = await page()
    vi.useFakeTimers()
    await shown
      .findAll('[role=option]')
      .find((each) => each.text() === 'Oldest first')!
      .trigger('click')
    await vi.advanceTimersByTimeAsync(500) // the headers' choices apply once they rest
    const rows = shown.get('[role=table]').text()
    expect(rows.indexOf('ojek')).toBeLessThan(rows.indexOf('kopi'))
  })

  it('loads the span picked in the header', async () => {
    const { shown, getJson } = await page()
    await shown.get('[data-test=date-from]').setValue('2026-10-01')
    await flushPromises()
    expect(getJson.mock.lastCall![1]).toMatchObject({ date_from: '2026-10-01' })
  })
})
