// Catatan's columns fit each language's words (boards DesktopEntriesJa, EntriesEn): Japanese
// dates get a wider date column on a desktop, the English "Receipt" header a wider last
// column on a phone.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import EntryCards from '@/components/entries/EntryCards.vue'
import EntryTable from '@/components/entries/EntryTable.vue'
import { switchLang } from '@/i18n'

afterEach(() => switchLang('en')) // the other tests read English (setup.ts)

function headerClasses(shown: ReturnType<typeof mount>): string {
  return shown.get('[role=row]').classes().join(' ')
}

describe("Catatan's columns", () => {
  it('give Japanese dates more room on a desktop', () => {
    switchLang('ja')
    const shown = mount(EntryTable, { props: { entries: [], businessId: null } })
    expect(headerClasses(shown)).toContain('168px')
  })

  it('keep the board’s date width in Indonesian', () => {
    switchLang('id')
    const shown = mount(EntryTable, { props: { entries: [], businessId: null } })
    expect(headerClasses(shown)).toContain('44px_140px')
  })

  it('give the English receipt header more room on a phone', () => {
    const shown = mount(EntryCards, { props: { entries: [], businessId: null, label: 'Entries' } })
    expect(headerClasses(shown)).toContain('_64px]')
  })
})
