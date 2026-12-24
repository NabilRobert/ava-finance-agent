// Liquid is the person's call (D103): Account switches each of Yosan's owned kinds, and the
// drawer switches one holding, with a way back to following its kind. What is owed has no
// switch.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import HoldingDrawer from '@/components/assets/HoldingDrawer.vue'
import KindLiquidityList from '@/components/assets/KindLiquidityList.vue'
import { chooseFixedKindLiquidity, customKinds, loadCustomKinds } from '@/lib/customKinds'
import { aDetail, aLine } from './assetsFixtures'

const STUBS = { stubs: { teleport: true } }

afterEach(() => vi.restoreAllMocks())

async function drawerOf(detail = aDetail()) {
  vi.spyOn(api, 'getJson').mockResolvedValue(detail)
  const shown = mount(HoldingDrawer, { props: { line: detail.line ?? aLine(), home: 'IDR' }, global: STUBS })
  await flushPromises()
  return shown
}

describe("Account's switches for Yosan's kinds", () => {
  it('shows each kind as liquid or not and asks to keep a flip', async () => {
    const rows = [
      { kind: 'bonds' as const, label: 'Bonds', isLiquid: true },
      { kind: 'property' as const, label: 'Property', isLiquid: false },
    ]
    const list = mount(KindLiquidityList, { props: { rows } })
    expect(list.get('[data-test=liquid-bonds]').attributes('aria-checked')).toBe('true')
    await list.get('[data-test=liquid-property]').trigger('click')
    expect(list.emitted('choose')).toEqual([['property', true]])
  })

  it("keeps a kind's answer with Yosan and reads the answers back", async () => {
    const put = vi.spyOn(api, 'putJson').mockResolvedValue({ kind: 'property', is_liquid: true })
    vi.spyOn(api, 'getJson').mockResolvedValue({ fixed_liquid: { property: true, bonds: true } })
    await chooseFixedKindLiquidity('property', true)
    await loadCustomKinds()
    expect(put).toHaveBeenCalledWith('/api/assets/kinds/fixed/property', { is_liquid: true })
    expect(customKinds.fixedLiquid).toEqual({ property: true, bonds: true })
  })
})

describe("a holding's own switch", () => {
  it('gives the holding its own answer when flipped', async () => {
    const shown = await drawerOf(aDetail({ line: aLine({ holding_id: 'gold', is_liquid: true }) }))
    const patch = vi.spyOn(api, 'patchJson').mockResolvedValue(aDetail({ is_liquid_chosen: false }))
    expect(shown.get('[data-test=holding-liquid]').text()).toContain('Follows its kind')
    await shown.get('[data-test=holding-liquid-switch]').trigger('click')
    await flushPromises()
    expect(patch).toHaveBeenCalledWith('/api/assets/holdings/gold', { is_liquid: false })
    expect(shown.emitted('changed')).toHaveLength(1) // the page reloads its totals
  })

  it('follows its kind again when asked', async () => {
    const shown = await drawerOf(aDetail({ is_liquid_chosen: true }))
    const patch = vi.spyOn(api, 'patchJson').mockResolvedValue(aDetail())
    expect(shown.get('[data-test=holding-liquid]').text()).toContain('Set for this holding only')
    await shown.get('[data-test=follow-kind]').trigger('click')
    await flushPromises()
    expect(patch).toHaveBeenCalledWith('/api/assets/holdings/gold', { is_liquid: null })
  })

  it('is not offered for what is owed', async () => {
    const owed = aDetail({ side: 'owed', kind: 'loan', line: aLine({ side: 'owed', kind: 'loan', is_liquid: false }) })
    const shown = await drawerOf(owed)
    expect(shown.find('[data-test=holding-liquid]').exists()).toBe(false)
  })
})
