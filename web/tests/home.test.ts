// Home's redesigned pieces (boards Main, BusinessHome, Desktop): the newest entries by day,
// the phone header's bell and change line, the pace chart's running totals, and the slim
// "Perlu dicek" band.
import { mount, RouterLinkStub } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import EntryRows from '@/components/entries/EntryRows.vue'
import HomeFigure from '@/components/home/HomeFigure.vue'
import HomeHero from '@/components/home/HomeHero.vue'
import HomePhoneTop from '@/components/home/HomePhoneTop.vue'
import HomeShortcuts from '@/components/home/HomeShortcuts.vue'
import UncategorisedNote from '@/components/categories/UncategorisedNote.vue'
import { runningTotals } from '@/lib/chart'
import { dayHeading } from '@/lib/dates'
import { bell } from '@/lib/bell'
import { saveSeenRelease } from '@/lib/preferences'
import type { Entry, PeriodTotal } from '@/lib/types'
import { LATEST, closeWhatsNew } from '@/lib/whatsNew'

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
  bell.isOn = false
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
  it('counts the unseen release on the bell', () => {
    bell.isOn = true
    const hero = mount(HomeHero, { props: { name: 'Sari Demo' }, ...STUB_LINKS })
    expect(hero.get('[data-test=bell-count]').text()).toBe('1')
  })

  it('counts nothing once the release was seen', () => {
    bell.isOn = true
    saveSeenRelease(LATEST.id)
    const hero = mount(HomeHero, { props: { name: 'Sari Demo' }, ...STUB_LINKS })
    expect(hero.find('[data-test=bell-count]').exists()).toBe(false)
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

describe('the big number in the phone header', () => {
  const PROPS = {
    monthName: 'December',
    previousName: 'November',
    spent: 6_400_000,
    earned: 10_000_000,
    currency: 'IDR',
    change: 12,
    shares: { spent: '64% of income', outcome: 'Kept 36% of income' },
  }
  const show = (props: Partial<typeof PROPS> | { change: null } = {}) =>
    mount(HomeFigure, { props: { ...PROPS, ...props }, attachTo: document.body })
  type Shown = ReturnType<typeof show>
  const amountOf = (shown: Shown): string => shown.get('[data-test=phone-figure] .sr-only').text()
  const headingOf = (shown: Shown): string => shown.get('[data-test=figure-heading]').text()

  it('starts on what is left, with its share of income', () => {
    const shown = show()
    expect(shown.get('[data-test=card-net]').attributes('aria-checked')).toBe('true')
    expect(headingOf(shown)).toBe('Left in December')
    expect(amountOf(shown)).toBe('Rp3.600.000')
    expect(shown.get('[data-test=figure-share]').text()).toBe('Kept 36% of income')
    expect(shown.get('[data-test=figure-change]').text()).toBe('Spent 12% more than in November')
  })

  it('shows only what was spent, with spending’s own share and pace', async () => {
    const shown = show()
    await shown.get('[data-test=card-spending]').trigger('click')
    expect(headingOf(shown)).toBe('December · spent')
    expect(amountOf(shown)).toBe('Rp6.400.000')
    expect(shown.get('[data-test=figure-share]').text()).toBe('64% of income')
    expect(shown.get('[data-test=figure-change]').text()).toBe('Spent 12% more than in November')
  })

  it('shows only what came in, and nothing about spending around it', async () => {
    const shown = show()
    await shown.get('[data-test=card-income]').trigger('click')
    expect(headingOf(shown)).toBe('December · income')
    expect(amountOf(shown)).toBe('+Rp10.000.000')
    expect(shown.find('[data-test=figure-share]').exists()).toBe(false)
    expect(shown.find('[data-test=figure-change]').exists()).toBe(false)
  })

  it('shows yen as yen', async () => {
    const shown = show({ currency: 'JPY', spent: 1_200 })
    await shown.get('[data-test=card-spending]').trigger('click')
    expect(amountOf(shown)).toBe('¥1,200')
  })

  it('moves the choice, and the focus, with the arrow keys', async () => {
    const shown = show()
    await shown.get('[data-test=card-net]').trigger('keydown', { key: 'ArrowRight' })
    expect(headingOf(shown)).toBe('December · spent')
    expect(document.activeElement?.getAttribute('data-test')).toBe('card-spending')
    await shown.get('[data-test=card-spending]').trigger('keydown', { key: 'ArrowLeft' })
    await shown.get('[data-test=card-net]').trigger('keydown', { key: 'ArrowLeft' })
    expect(headingOf(shown)).toBe('December · income')
  })

  it('says spending is down on last month at the same date', () => {
    expect(show({ change: -8 }).text()).toContain('Spent 8% less than in November')
  })

  it('says nothing about the pace when there is nothing to compare', () => {
    expect(show({ change: null }).text()).not.toContain('than in')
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
