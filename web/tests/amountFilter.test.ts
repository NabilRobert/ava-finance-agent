// Catatan's Amount header: a range in the shown currency (entries in the other currency
// fall outside it, D39) and an order, biggest or smallest first, that keeps the shown
// currency's entries together at the top.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { NO_FILTERS, inOrder, passes } from '@/lib/columnFilters'
import type { Entry, EntryList } from '@/lib/types'
import EntriesPage from '@/pages/EntriesPage.vue'

function entry(name: string, amount: number, currency = 'IDR'): Entry {
  return {
    entry_id: name,
    transaction_name: name,
    amount_minor: amount,
    currency,
    direction: 'spending',
    category: 'Makan',
    occurred_on: '2026-12-09',
    receipts: [],
  } as unknown as Entry
}

const KOPI = entry('kopi', 35_000)
const BAKSO = entry('bakso', 23_500)
const SEPATU = entry('sepatu', 450_000)
const RAMEN = entry('ramen', 1_200, 'JPY')
const ALL = [KOPI, BAKSO, SEPATU, RAMEN]

function inRange(min: number | null, max: number | null): string[] {
  const filters = { ...NO_FILTERS, amount: { min, max } }
  return ALL.filter((each) => passes(each, filters, 'IDR')).map((each) => each.transaction_name)
}

describe('an amount range', () => {
  it('keeps amounts from the lower bound to the upper, both included', () => {
    expect(inRange(23_500, 35_000)).toEqual(['kopi', 'bakso'])
  })

  it('takes a missing bound as no bound', () => {
    expect(inRange(100_000, null)).toEqual(['sepatu'])
    expect(inRange(null, 30_000)).toEqual(['bakso'])
  })

  it('leaves out entries in the other currency once a bound is set, and only then', () => {
    expect(inRange(0, null)).not.toContain('ramen')
    expect(inRange(null, null)).toContain('ramen')
  })
})

describe('the amount order', () => {
  const order = (choice: 'newest' | 'biggest' | 'smallest') =>
    inOrder(ALL, choice, 'IDR').map((each) => each.transaction_name)

  it('puts the biggest first, the other currency after', () => {
    expect(order('biggest')).toEqual(['sepatu', 'kopi', 'bakso', 'ramen'])
  })

  it('puts the smallest first, the other currency after', () => {
    expect(order('smallest')).toEqual(['bakso', 'kopi', 'sepatu', 'ramen'])
  })

  it('leaves newest first as the list came', () => {
    expect(order('newest')).toEqual(['kopi', 'bakso', 'sepatu', 'ramen'])
  })
})

describe('Catatan, by amount', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('narrows to the typed range and orders the biggest first', async () => {
    const list: EntryList = { entries: [KOPI, BAKSO, SEPATU], totals_minor_units: {}, is_truncated: false }
    vi.spyOn(api, 'getJson').mockResolvedValue(list)
    const page = mount(EntriesPage, { global: { stubs: { RouterLink: true, teleport: true } } })
    await flushPromises()
    vi.useFakeTimers()
    const table = page.get('[role=table]')
    await table.get("[aria-label='Filter by Amount']").trigger('click')
    await page
      .findAll('[role=option]')
      .find((each) => each.text() === 'Biggest first')!
      .trigger('click')
    await page.get('[data-test=amount-min]').setValue('30.000')
    await vi.advanceTimersByTimeAsync(500) // the headers' choices apply once they rest
    const rows = page.get('[role=table]').text()
    expect(rows.indexOf('sepatu')).toBeLessThan(rows.indexOf('kopi'))
    expect(rows).not.toContain('bakso')
  })
})
