// Home's redesigned pieces (boards Main, BusinessHome, Desktop): the newest entries by day,
// the phone header's bell and change line, the pace chart's running totals, and the slim
// "Perlu dicek" band.
import { mount, RouterLinkStub } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import EntryRows from '@/components/entries/EntryRows.vue'
import HomeHero from '@/components/home/HomeHero.vue'
import HomeLeftover from '@/components/home/HomeLeftover.vue'
import HomePhoneTop from '@/components/home/HomePhoneTop.vue'
import HomeShortcuts from '@/components/home/HomeShortcuts.vue'
import UncategorisedNote from '@/components/categories/UncategorisedNote.vue'
import { runningTotals } from '@/lib/chart'
import { dayHeading } from '@/lib/dates'
import { saveSeenRelease } from '@/lib/preferences'
import type { Entry, PeriodTotal } from '@/lib/types'
import { LATEST, closeWhatsNew, whatsNew } from '@/lib/whatsNew'

// Links render their text, so a test can read it; the scope pill needs the router and session.
const LINK = { template: '<a class="link"><slot /></a>' }
const STUB_LINKS = { global: { stubs: { RouterLink: LINK, ScopeSwitch: true } } }

function entry(id: string, day: string, time: string): Entry {
  return {
    entry_id: id,
    transaction_name: `item ${id}`,
    amount_minor: 10_000,
    currency: 'IDR',
    occurred_on: day,
    occurred_time: time,
    direction: 'spending',
    category: 'Makan',
  }
}

function dayTotal(period: string, total: number, direction = 'spending', currency = 'IDR'): PeriodTotal {
  return { period, direction, currency, total_minor: total }
}

afterEach(() => {
  closeWhatsNew()
  localStorage.clear()
})

describe('the newest entries grouped by day', () => {
  it('heads each day once, before its first entry', () => {
    const entries = [
      entry('a', '2026-12-07', '08:40'),
      entry('b', '2026-12-07', '19:30'),
      entry('c', '2026-12-01', '09:00'),
    ]
    const rows = mount(EntryRows, { props: { entries, byDay: true } })
    const headings = rows.findAll('li.text-xs').map((heading) => heading.text())
    expect(headings).toEqual(['Monday 7 December', 'Tuesday 1 December'])
  })

  it('shows only the time on each row, as the day is in its heading', () => {
    const rows = mount(EntryRows, { props: { entries: [entry('a', '2026-12-07', '08:40')], byDay: true } })
    const row = rows.findAll('li')[1]!
    expect(row.text()).toContain('Makan · 08:40')
    expect(row.text()).not.toContain('7 Dec')
  })
})

describe('a day heading', () => {
  it('names the weekday, the day and the month in Indonesian', () => {
    expect(dayHeading('id', '2026-12-07')).toBe('Senin, 7 Desember')
  })
})

describe('the phone header', () => {
  it('opens what is new from the bell', async () => {
    const hero = mount(HomeHero, { props: { name: 'Sari Demo' }, ...STUB_LINKS })
    await hero.get('[data-test=bell]').trigger('click')
    expect(whatsNew.isOpen).toBe(true)
  })

  it('marks the bell while the latest release is unseen', () => {
    const hero = mount(HomeHero, { props: { name: 'Sari Demo' }, ...STUB_LINKS })
    expect(hero.find('[data-test=bell-dot]').exists()).toBe(true)
  })

  it('drops the mark once the latest release has been seen', () => {
    saveSeenRelease(LATEST.id)
    const hero = mount(HomeHero, { props: { name: 'Sari Demo' }, ...STUB_LINKS })
    expect(hero.find('[data-test=bell-dot]').exists()).toBe(false)
  })

  it('greets a person by the time of day alone, their full name under it', () => {
    const hero = mount(HomeHero, { props: { name: 'Sari Demo' }, ...STUB_LINKS })
    expect(hero.text()).not.toContain(', Sari')
    expect(hero.text()).toContain('Sari Demo')
  })

  it('greets a business by first name, its name standing as the title', () => {
    const hero = mount(HomeHero, { props: { name: 'Sari Demo', isBusiness: true }, ...STUB_LINKS })
    expect(hero.text()).toContain(', Sari')
    expect(hero.text()).not.toContain('Sari Demo')
  })
})

describe('the way into Insights on a phone', () => {
  // Insights sits under More on a phone, so Home always leads there.
  const top = {
    name: 'Sari Demo',
    monthName: 'December',
    previousName: 'November',
    spent: 0,
    earned: 0,
    currency: 'IDR',
  }

  it('says there is news when the month can be compared with the last', () => {
    const home = mount(HomePhoneTop, { props: { ...top, change: 12 }, ...STUB_LINKS })
    expect(home.get('[data-test=insight-nudge]').text()).toContain('Yosan has new insights')
  })

  it('has the button to add an entry, which the bottom bar no longer has', () => {
    const home = mount(HomePhoneTop, {
      props: { ...top, change: null },
      global: { stubs: { RouterLink: RouterLinkStub } },
    })
    const add = home.findAllComponents(RouterLinkStub).find((link) => link.attributes('data-test') === 'phone-add')
    expect(add?.props('to')).toBe('/add')
  })

  it('still leads there before there is anything to compare', () => {
    const home = mount(HomePhoneTop, { props: { ...top, change: null }, ...STUB_LINKS })
    expect(home.get('[data-test=insight-nudge]').text()).toContain('See your money’s trends in Insights')
  })
})

describe('what is left this month', () => {
  const PROPS = { monthName: 'December', previousName: 'November', leftover: 13_903_000, currency: 'IDR' }

  it('says spending is up on last month at the same date', () => {
    const shown = mount(HomeLeftover, { props: { ...PROPS, change: 12 } })
    expect(shown.text()).toContain('Spent 12% more than in November')
  })

  it('says spending is down on last month at the same date', () => {
    const shown = mount(HomeLeftover, { props: { ...PROPS, change: -8 } })
    expect(shown.text()).toContain('Spent 8% less than in November')
  })

  it('says nothing about the pace when there is nothing to compare', () => {
    const shown = mount(HomeLeftover, { props: { ...PROPS, change: null } })
    expect(shown.text()).not.toContain('than in')
  })
})

describe('running totals for the pace chart', () => {
  it('adds spending up day by day, counting days with none', () => {
    const totals = [dayTotal('2026-12-01', 100), dayTotal('2026-12-03', 50)]
    expect(runningTotals(totals, '2026-12', 4)).toEqual([100, 100, 150, 150])
  })

  it('leaves out income, other currencies and other months', () => {
    const totals = [
      dayTotal('2026-12-01', 100),
      dayTotal('2026-12-01', 999, 'income'),
      dayTotal('2026-12-01', 999, 'spending', 'JPY'),
      dayTotal('2026-11-30', 999),
    ]
    expect(runningTotals(totals, '2026-12', 2)).toEqual([100, 100])
  })
})

describe('the first-run shortcuts', () => {
  it('offer only adding and asking, as there are no insights yet', () => {
    const shortcuts = mount(HomeShortcuts, { props: { isBusiness: false, isFirstRun: true }, ...STUB_LINKS })
    expect(shortcuts.findAll('a.link')).toHaveLength(2)
  })
})

describe('the "to check" band', () => {
  it('heads the link to uncategorised entries on a business phone', () => {
    const band = mount(UncategorisedNote, { props: { count: 2, band: true }, ...STUB_LINKS })
    expect(band.get('h2').text()).toBe('Worth a look')
    expect(band.text()).toContain('2 entries without a category')
  })

  it('shows nothing when every entry has a category', () => {
    const band = mount(UncategorisedNote, { props: { count: 0, band: true }, ...STUB_LINKS })
    expect(band.html()).toBe('<!--v-if-->')
  })
})
