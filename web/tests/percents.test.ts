// A percent with every number that is part of a whole, and a change where it isn't: shares
// come from lib/shares.ts, so they make 100%, a small one reads "<1%" and only all of it
// reads 100%; what is owed is told against what is owned.
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { i18n } from '@/i18n'
import CategoryDonut from '@/components/categories/CategoryDonut.vue'
import HoldingList from '@/components/assets/HoldingList.vue'
import KindBreakdown from '@/components/assets/KindBreakdown.vue'
import NetWorthCard from '@/components/assets/NetWorthCard.vue'
import { holdingShares, kindShares } from '@/lib/holdingLines'
import { ratioPercent } from '@/lib/shares'
import { aLine, aWorth } from './assetsFixtures'

const t = i18n.global.t as (key: string, params?: Record<string, unknown>) => string

describe('each holding in a list', () => {
  it('shows its share of its side, and the shares make 100%', () => {
    const lines = [
      aLine({ holding_id: 'a', value: 1 }),
      aLine({ holding_id: 'b', value: 1 }),
      aLine({ holding_id: 'c', value: 1 }),
      aLine({ holding_id: 'd', value: null }),
    ]
    expect(holdingShares(lines)).toEqual([34, 33, 33, null])
  })

  it('reads the share beside the holding', () => {
    const lines = [aLine({ holding_id: 'a', value: 995 }), aLine({ holding_id: 'b', value: 5 })]
    const props = { side: 'owned' as const, lines, total: 1000, currency: 'IDR' as const, customKinds: [] }
    const list = mount(HoldingList, { props })
    expect(list.findAll('[data-test=holding-share]').map((share) => share.text())).toEqual(['99%', '<1%'])
  })
})

describe('the breakdown by kind', () => {
  it('splits a kind whose holdings answer differently, so the headings make the Liquid tile', () => {
    const worth = aWorth([
      aLine({ holding_id: 'a', kind: 'property', value: 600, is_liquid: true }),
      aLine({ holding_id: 'b', kind: 'property', value: 400, is_liquid: false }),
    ])
    const shares = kindShares(worth).map((share) => [share.kind, share.isLiquid, share.percent])
    expect(shares).toEqual([
      ['property', true, 60],
      ['property', false, 40],
    ])
  })

  it('gives each owed kind its share of what is owed, and each bar part a tooltip', () => {
    const worth = aWorth([
      aLine({ holding_id: 'gold', kind: 'gold', value: 100 }),
      aLine({ holding_id: 'kpr', side: 'owed', kind: 'loan', value: 300, is_liquid: false }),
      aLine({ holding_id: 'card', side: 'owed', kind: 'other', value: 100, is_liquid: false }),
    ])
    const breakdown = mount(KindBreakdown, { props: { worth } })
    expect(breakdown.get('[data-test=kind-loan]').text()).toContain('75%')
    expect(breakdown.get('[data-test=kind-other]').text()).toContain('25%')
    expect(breakdown.get('[data-test=segment-gold]').attributes('title')).toBe('Gold · 100%')
  })
})

describe('what is owed on the net worth card', () => {
  it('is told as a percent of what is owned, past 100% when it is more', async () => {
    const props = { day: '2026-12-24', net: -50, owned: 100, owed: 150, excluded: 0, currency: 'IDR' as const }
    const card = mount(NetWorthCard, { props })
    await flushPromises()
    expect(card.get('[data-test=owed-share]').text()).toBe('150% of what you own')
  })

  it('never reads 100% short of all of it, nor anything against nothing owned', () => {
    expect(ratioPercent(996, 1000)).toBe(99)
    expect(ratioPercent(3, 1000)).toBe('underOne')
    expect(ratioPercent(10, 0)).toBeNull()
  })
})

describe('the category donut', () => {
  it('reads shares that make 100% and never 0% for a small one', () => {
    const totals = new Map([
      ['Makan', 1000],
      ['Kopi', 1000],
      ['Parkir', 1000],
      ['Permen', 1],
    ])
    const donut = mount(CategoryDonut, { props: { totals, centerLabel: 'Spent', currency: 'IDR' } })
    const shares = donut.findAll('[data-test=slice-share]').map((share) => share.text())
    expect(shares).toEqual(['34%', '33%', '33%', '<1%'])
    expect(t('assets.liquid.underOne')).toBe('<1%')
  })
})
