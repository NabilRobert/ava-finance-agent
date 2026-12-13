// Catatan's search: every typed word must appear in an entry's name or category, in any
// case and order; it narrows the table and the totals, and works with the column filters.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { isSearching, matchesSearch } from '@/lib/entrySearch'
import type { Entry, EntryList } from '@/lib/types'
import EntriesPage from '@/pages/EntriesPage.vue'

function entry(name: string, category: string | null, amount = 10_000): Entry {
  return {
    entry_id: name,
    transaction_name: name,
    amount_minor: amount,
    currency: 'IDR',
    direction: 'spending',
    category,
    occurred_on: '2026-12-09',
    receipts: [],
  } as unknown as Entry
}

const KOPI = entry('Kopi Susu', 'Makan', 35_000)
const OJEK = entry('ojek kantor', 'Transport', 20_000)
const PARKIR = entry('parkir', null, 5_000)

describe('what a search matches', () => {
  it('finds a word in the name, in any case', () => {
    expect(matchesSearch(KOPI, 'kopi')).toBe(true)
    expect(matchesSearch(KOPI, 'SUSU')).toBe(true)
  })

  it('needs every word, from the name or the category, in any order', () => {
    expect(matchesSearch(KOPI, 'makan kopi')).toBe(true)
    expect(matchesSearch(KOPI, 'kopi transport')).toBe(false)
  })

  it('counts an entry with no category as Lainnya', () => {
    expect(matchesSearch(PARKIR, 'lainnya')).toBe(true)
  })

  it('treats spaces alone as no search', () => {
    expect(isSearching('   ')).toBe(false)
    expect(matchesSearch(OJEK, '   ')).toBe(true)
  })
})

describe('Catatan, searched', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  async function page() {
    const list: EntryList = { entries: [KOPI, OJEK, PARKIR], totals_minor_units: {}, is_truncated: false }
    vi.spyOn(api, 'getJson').mockResolvedValue(list)
    const shown = mount(EntriesPage, { global: { stubs: { RouterLink: true, teleport: true } } })
    await flushPromises()
    vi.useFakeTimers()
    return shown
  }

  it('waits for typing to pause, then shows only the matching entries and totals them', async () => {
    const shown = await page()
    await shown.get('[data-test=search]').setValue('ojek')
    const whileTyping = shown.get('[role=table]').text()
    await vi.advanceTimersByTimeAsync(1000)
    const table = shown.get('[role=table]').text()
    expect(whileTyping).toContain('Kopi Susu')
    expect(table).toContain('ojek kantor')
    expect(table).not.toContain('Kopi Susu')
    expect(shown.get('[data-test=totals]').text()).toContain('20.000')
  })

  it('shows it is searching while it waits', async () => {
    const shown = await page()
    await shown.get('[data-test=search]').setValue('ojek')
    expect({
      badge: shown.find('[data-test=search-badge-searching]').exists(),
      pulsing: shown.find('.searching').exists(),
      status: shown.find('[role=status]').text(),
    }).toEqual({ badge: true, pulsing: true, status: 'Searching…' })
  })

  it('shows a check for a moment once it finds entries', async () => {
    const shown = await page()
    await shown.get('[data-test=search]').setValue('ojek')
    await vi.advanceTimersByTimeAsync(1000)
    const found = shown.find('[data-test=search-badge-found]').exists()
    await vi.advanceTimersByTimeAsync(1200)
    expect(found).toBe(true)
    expect(shown.find('[data-test^=search-badge]').exists()).toBe(false)
    expect(shown.find('.searching').exists()).toBe(false)
  })

  it('slides the found rows in once the check has gone, then settles', async () => {
    const shown = await page()
    await shown.get('[data-test=search]').setValue('ojek')
    await vi.advanceTimersByTimeAsync(1000 + 1200)
    const sliding = shown.find('.search-reveal').exists()
    await vi.advanceTimersByTimeAsync(700)
    expect(sliding).toBe(true)
    expect(shown.find('.search-reveal').exists()).toBe(false)
  })

  it('shows an X when nothing matches', async () => {
    const shown = await page()
    await shown.get('[data-test=search]').setValue('pesawat')
    await vi.advanceTimersByTimeAsync(1000)
    expect(shown.find('[data-test=search-badge-none]').exists()).toBe(true)
  })

  it('searches at once on Enter', async () => {
    const shown = await page()
    const field = shown.get('[data-test=search]')
    await field.setValue('ojek')
    await field.trigger('keydown', { key: 'Enter' })
    expect(shown.get('[role=table]').text()).not.toContain('Kopi Susu')
  })
})
