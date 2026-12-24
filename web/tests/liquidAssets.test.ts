// Liquid and non-liquid on the Assets page (D95): the split of what is owned as two stat
// tiles under net worth, and "By kind" grouped under the two, with a line on what liquid
// means. Yosan says which holdings are liquid; the page only lays the totals out.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { switchLang } from '@/i18n'
import { kindShares, liquidParts } from '@/lib/holdingLines'
import AssetsOverview from '@/components/assets/AssetsOverview.vue'
import KindBreakdown from '@/components/assets/KindBreakdown.vue'
import { aLine, aWorth } from './assetsFixtures'

const SAVINGS = aLine({ holding_id: 's', kind: 'savings', value: 1_000_000 })
const CAR = aLine({ holding_id: 'c', kind: 'vehicle', value: 2_000_000, is_liquid: false })
const LOAN = aLine({ holding_id: 'l', side: 'owed', kind: 'loan', value: 500_000, is_liquid: false })
const HISTORY = { home_currency: 'IDR' as const, points: [] }

afterEach(() => switchLang('en')) // the other tests read English (setup.ts)

// A house beside the small accounts most people have: liquid is 0.46% of what is owned.
const HOUSE = aLine({ holding_id: 'house', kind: 'property', value: 2_000_000_000, is_liquid: false })
const HOUSE_AND_ACCOUNTS = [
  HOUSE,
  aLine({ holding_id: 'gold', kind: 'gold', value: 10_000_000, is_liquid: false }),
  aLine({ holding_id: 'savings', kind: 'savings', value: 5_000_000 }),
  aLine({ holding_id: 'yen', kind: 'foreign_currency', value: 3_000_000 }),
  aLine({ holding_id: 'cash', kind: 'cash', value: 1_000_000 }),
  aLine({ holding_id: 'wallet', kind: 'e_wallet', value: 200_000 }),
]
// The same house beside 20 of the person's own liquid kinds (the most allowed) of Rp500.000.
const HOUSE_AND_OWN_KINDS = [
  HOUSE,
  ...Array.from({ length: 20 }, (_, index) =>
    aLine({ holding_id: `own${index}`, kind: 'other', custom_kind_id: `own${index}`, value: 500_000 }),
  ),
]

describe('the liquid and non-liquid shares', () => {
  it('are of what is owned, and always make 100% together', () => {
    const parts = liquidParts(aWorth([SAVINGS, CAR, LOAN]))
    expect(parts.map((part) => [part.key, part.value, part.percent])).toEqual([
      ['liquid', 1_000_000, 33],
      ['notLiquid', 2_000_000, 67],
    ])
  })

  it('are none when nothing is owned', () => {
    expect(liquidParts(aWorth([LOAN])).map((part) => part.percent)).toEqual([0, 0])
  })

  // 995 of 1,000 rounds to 100%, which would say nothing is non-liquid beside a total of Rp5.
  it('never show a part as 0% or 100%', () => {
    const nearlyAll = aLine({ holding_id: 'a', kind: 'savings', value: 995 })
    const sliver = aLine({ holding_id: 'b', kind: 'vehicle', value: 5, is_liquid: false })
    expect(liquidParts(aWorth([nearlyAll, sliver])).map((part) => part.percent)).toEqual([99, 'underOne'])
    expect(liquidParts(aWorth([sliver, { ...nearlyAll, is_liquid: false }])).map((part) => part.percent)).toEqual([
      0, 100,
    ])
  })
})

describe('each kind’s share', () => {
  it('shows a sliver as "<1%", never 0%', () => {
    const silver = aLine({ holding_id: 'g', kind: 'silver', value: 1_295_001 })
    const house = aLine({ holding_id: 'h', kind: 'property', value: 400_000_000, is_liquid: false })
    expect(kindShares(aWorth([silver, house])).map((share) => share.percent)).toEqual(['underOne', 99])
  })

  it('shows a kind that is all of its side as 100%, owned or owed', () => {
    expect(kindShares(aWorth([SAVINGS, LOAN])).map((share) => share.percent)).toEqual([100, 100])
  })
})

// The tile once rounded a 0.46% liquid share up to 4%, and 20 small kinds up to 20%.
describe('the liquid share beside a house', () => {
  it.each([
    ['small accounts', HOUSE_AND_ACCOUNTS],
    ['20 small kinds of their own', HOUSE_AND_OWN_KINDS],
  ])('reads "<1%" with %s', (_, lines) => {
    expect(liquidParts(aWorth(lines)).map((part) => part.percent)).toEqual(['underOne', 99])
    const page = mount(AssetsOverview, { props: { worth: aWorth(lines), history: HISTORY } })
    expect(page.get('[data-test=stat-liquid]').text()).toContain('<1% of assets')
  })

  it('shows each kind within a point of its bar', () => {
    for (const share of kindShares(aWorth(HOUSE_AND_ACCOUNTS))) {
      if (share.percent === 'underOne') expect(share.width).toBeLessThan(1)
      else expect(Math.abs((share.percent ?? 0) - share.width)).toBeLessThan(1)
    }
  })

  it('says "<1%" in the reader’s language', () => {
    switchLang('ja')
    const breakdown = mount(KindBreakdown, { props: { worth: aWorth(HOUSE_AND_ACCOUNTS) } })
    expect(breakdown.get('[data-test=group-liquid]').text()).toContain('1%未満')
  })
})

describe('the liquid tiles under net worth', () => {
  it('show each total with its share of what is owned', () => {
    const page = mount(AssetsOverview, { props: { worth: aWorth([SAVINGS, CAR]), history: HISTORY } })
    expect(page.get('[data-test=stat-liquid]').text()).toContain('Rp1.000.000')
    expect(page.get('[data-test=stat-liquid]').text()).toContain('33% of assets')
    expect(page.get('[data-test=stat-notLiquid]').text()).toContain('67% of assets')
  })

  it('are left out while nothing is owned', () => {
    const page = mount(AssetsOverview, { props: { worth: aWorth([LOAN]), history: HISTORY } })
    expect(page.find('[data-test=stat-liquid]').exists()).toBe(false)
  })
})

describe('"By kind" grouped by liquid', () => {
  it('heads each group with its total, liquid first, then what is owed', () => {
    const breakdown = mount(KindBreakdown, { props: { worth: aWorth([CAR, SAVINGS, LOAN]) } })
    const rows = breakdown.findAll('li').map((row) => row.attributes('data-test'))
    expect(rows).toEqual(['group-liquid', 'kind-savings', 'group-notLiquid', 'kind-vehicle', 'kind-loan'])
    expect(breakdown.get('[data-test=group-liquid]').text()).toContain('33%')
    expect(breakdown.get('[data-test=liquid-note]').text()).toContain('Liquid means')
  })

  it('puts liquid kinds first on the bar, even when smaller', () => {
    expect(kindShares(aWorth([CAR, SAVINGS])).map((share) => share.key)).toEqual(['savings', 'vehicle'])
  })

  it('leaves out a group with nothing in it', () => {
    const breakdown = mount(KindBreakdown, { props: { worth: aWorth([SAVINGS]) } })
    expect(breakdown.find('[data-test=group-notLiquid]').exists()).toBe(false)
  })
})
