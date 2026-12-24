// A person's own kind named like one of Yosan's (made before D103 added "Obligasi") never
// gives two choices or rows that read alike: Yosan's is marked as Yosan's (bug 108).
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { i18n } from '@/i18n'
import KindBreakdown from '@/components/assets/KindBreakdown.vue'
import { fixedKindName, kindOptions, type CustomKind } from '@/lib/customKinds'
import { aLine, aWorth } from './assetsFixtures'

const t = i18n.global.t as (key: string, params?: Record<string, unknown>) => string
const OWN_BONDS: CustomKind = {
  kind_id: 'own-bonds',
  name: 'bonds ',
  side: 'owned',
  colour: 'gold',
  icon: 'scroll',
  is_liquid: true,
}

describe("Yosan's kind beside an own kind of the same name", () => {
  it('is marked as Yosan’s in a picker', () => {
    const labels = kindOptions(['bonds', 'gold'], [OWN_BONDS], t).map((option) => option.label)
    expect(labels).toEqual(['Bonds (Yosan)', 'Gold', 'bonds '])
  })

  it('keeps its plain name with no own kind of that name', () => {
    expect(fixedKindName('bonds', [], t)).toBe('Bonds')
  })

  it('is marked as Yosan’s in the breakdown by kind', () => {
    const worth = {
      ...aWorth([
        aLine({ holding_id: 'sbn', kind: 'bonds', value: 100 }),
        aLine({ holding_id: 'mine', kind: 'other', custom_kind_id: 'own-bonds', value: 50 }),
      ]),
      custom_kinds: [OWN_BONDS],
    }
    const breakdown = mount(KindBreakdown, { props: { worth } })
    expect(breakdown.get('[data-test=kind-bonds]').text()).toContain('Bonds (Yosan)')
  })
})
