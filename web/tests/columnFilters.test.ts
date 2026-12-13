// Catatan's column filters: the Category and Receipt headers each hold a checklist, nothing
// ticked shows everything, and a filter that matches nothing says so with a way back.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { NO_FILTERS, categoryOptions, passes } from '@/lib/columnFilters'
import type { Entry, EntryList } from '@/lib/types'
import EntriesPage from '@/pages/EntriesPage.vue'

function entry(name: string, category: string | null, receipts: number): Entry {
  return {
    entry_id: name,
    transaction_name: name,
    amount_minor: 10_000,
    currency: 'IDR',
    direction: category === 'Gaji' ? 'income' : 'spending',
    category,
    occurred_on: '2026-12-09',
    receipts: Array.from({ length: receipts }, (_, index) => ({ attachment_id: `${name}-${index}` })),
  } as unknown as Entry
}

const KOPI = entry('kopi', 'Makan', 0)
const OJEK = entry('ojek', 'Transport', 1)
const PARKIR = entry('parkir', null, 0)
const GAJI = entry('gaji', 'Gaji', 1)
const ALL = [KOPI, OJEK, PARKIR, GAJI]

function names(filters = NO_FILTERS): string[] {
  return ALL.filter((each) => passes(each, filters)).map((each) => each.transaction_name)
}

describe('which entries the column filters let through', () => {
  it('lets everything through while nothing is ticked', () => {
    expect(names()).toEqual(['kopi', 'ojek', 'parkir', 'gaji'])
  })

  it('shows any of the ticked categories, counting no category as Lainnya', () => {
    expect(names({ categories: ['Makan', 'Lainnya'], receipts: [] })).toEqual(['kopi', 'parkir'])
  })

  it('shows entries with or without a receipt', () => {
    expect(names({ categories: [], receipts: ['with'] })).toEqual(['ojek', 'gaji'])
    expect(names({ categories: [], receipts: ['without'] })).toEqual(['kopi', 'parkir'])
  })

  it('needs both columns to match when both are filtered', () => {
    expect(names({ categories: ['Makan', 'Transport'], receipts: ['with'] })).toEqual(['ojek'])
  })
})

describe('the Category header’s checklist', () => {
  it('lists the categories in use in Yosan’s order, and keeps a tick from an earlier span', () => {
    const options = categoryOptions([GAJI, OJEK, KOPI], ['Hiburan'])
    expect(options.map((option) => option.value)).toEqual(['Makan', 'Transport', 'Hiburan', 'Gaji'])
  })
})

describe('Catatan, filtered by its columns', () => {
  afterEach(() => vi.restoreAllMocks())

  async function page() {
    const list: EntryList = { entries: ALL, totals_minor_units: {}, is_truncated: false }
    vi.spyOn(api, 'getJson').mockResolvedValue(list)
    const shown = mount(EntriesPage, { global: { stubs: { RouterLink: true, teleport: true } } })
    await flushPromises()
    return shown
  }

  async function tick(shown: Awaited<ReturnType<typeof page>>, header: number, label: string) {
    const table = shown.get('[role=table]')
    await table.findAll('[data-test=column-filter]')[header]!.trigger('click')
    const option = shown.findAll('[role=option]').find((each) => each.text() === label)!
    await option.trigger('click')
  }

  it('shows only the ticked category in the table', async () => {
    const shown = await page()
    await tick(shown, 0, 'Makan')
    const table = shown.get('[role=table]').text()
    expect(table).toContain('kopi')
    expect(table).not.toContain('ojek')
    expect(shown.get('[data-test=column-filter]').text()).toContain('1')
  })

  it('ticks several categories at once', async () => {
    const shown = await page()
    await tick(shown, 0, 'Makan')
    const transport = shown.findAll('[role=option]').find((each) => each.text() === 'Transport')!
    await transport.trigger('click')
    const table = shown.get('[role=table]').text()
    expect(table).toContain('kopi')
    expect(table).toContain('ojek')
    expect(table).not.toContain('gaji')
  })

  it('says when nothing matches, and clearing shows every entry again', async () => {
    const shown = await page()
    await tick(shown, 0, 'Makan')
    await tick(shown, 1, 'With receipt')
    expect(shown.get('[data-test=empty-state]').text()).toContain('No entries match your search or filters.')
    await shown.get('[data-test=empty-state] button').trigger('click')
    expect(shown.get('[role=table]').text()).toContain('gaji')
  })
})
