// Catatan's filters (boards Entries, DesktopEntries): the phone's month button sets the span
// the page lists, "every month" starts at the oldest entry, and months read in each
// language's own order.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EntryFilters from '@/components/entries/EntryFilters.vue'
import PickerMenu from '@/components/PickerMenu.vue'
import { shortMonthYear } from '@/lib/dates'
import { currentMonth } from '@/lib/month'

const DECEMBER = { from: '2026-12-01', to: '2026-12-31' }

function filters(range = DECEMBER, firstDay: string | null = '2022-03-14') {
  return mount(EntryFilters, {
    props: {
      range,
      direction: '' as const,
      category: '',
      today: '2026-12-09',
      firstDay,
      currencies: [],
      currency: 'IDR',
      counts: null,
      isLoading: false,
    },
  })
}

// The phone's month menu is the first picker; the category menu comes after it.
function monthMenu(shown: ReturnType<typeof filters>) {
  return shown.findAllComponents(PickerMenu)[0]!
}

// PickerMenu is generic, so its props read as a plain record here.
function menuProps(shown: ReturnType<typeof filters>): Record<string, unknown> {
  return monthMenu(shown).props() as Record<string, unknown>
}

describe("Catatan's month button", () => {
  it('lists the picked month, start to end', async () => {
    const shown = filters()
    const month = currentMonth()
    await monthMenu(shown).vm.$emit('update:modelValue', month)
    const [year = 0, monthNumber = 1] = month.split('-').map(Number)
    const lastDay = new Date(Date.UTC(year, monthNumber, 0)).getUTCDate()
    expect(shown.emitted('update:range')!.at(-1)).toEqual([{ from: `${month}-01`, to: `${month}-${lastDay}` }])
  })

  it('lists every month from the oldest entry when asked for all', async () => {
    const shown = filters()
    await monthMenu(shown).vm.$emit('update:modelValue', 'all')
    expect(shown.emitted('update:range')!.at(-1)).toEqual([{ from: '2022-03-14', to: '2026-12-31' }])
  })

  it('names a span picked on a desktop instead of a month', () => {
    const shown = filters({ from: '2026-10-01', to: '2026-12-31' })
    expect(menuProps(shown).short).toBe('1 Oct – 31 Dec 2026')
  })

  it('tells a screen reader which month it shows', () => {
    const shown = filters({ from: `${currentMonth()}-01`, to: '2099-12-31' })
    expect(menuProps(shown).label).toMatch(/^Month: /)
  })
})

describe('a short month with its year', () => {
  it('reads in each language’s own order', () => {
    expect(shortMonthYear('id', '2026-12')).toBe('Des 2026')
    expect(shortMonthYear('ja', '2026-12')).toBe('2026年12月')
  })
})
