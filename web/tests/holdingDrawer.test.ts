// A holding's drawer (boards AsetDrawer, AsetDrawerEdit, AsetDrawerError): fields being
// typed survive a change to the dated amounts, and a holding gone elsewhere says so.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import HoldingDrawer from '@/components/assets/HoldingDrawer.vue'
import { aDetail, aLine } from './assetsFixtures'

const STUBS = { stubs: { teleport: true } }
const GOLD = aDetail()

async function drawer() {
  vi.spyOn(api, 'getJson').mockResolvedValue(GOLD)
  const shown = mount(HoldingDrawer, { props: { line: GOLD.line ?? aLine(), home: 'IDR' }, global: STUBS })
  await flushPromises()
  return shown
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe("a holding's drawer", () => {
  it('keeps a name being typed when an amount is fixed', async () => {
    const shown = await drawer()
    vi.spyOn(api, 'patchJson').mockResolvedValue(GOLD)
    await shown.get('[data-test=edit-name]').setValue('Gold bar, Antam')
    await shown.findAll('[data-test=fix-amount]')[1]!.trigger('click')
    await shown.get('[data-test=amount-value]').setValue('7.25')
    await shown.get('[data-test=amount-save]').trigger('click')
    await flushPromises()
    expect((shown.get('[data-test=edit-name]').element as HTMLInputElement).value).toBe('Gold bar, Antam')
  })
})

describe('a holding gone elsewhere', () => {
  it('says it is gone, without a retry that can never work, and has the page reload', async () => {
    vi.spyOn(api, 'getJson').mockRejectedValue(new api.ApiError(404, "no such holding of this person's"))
    const shown = mount(HoldingDrawer, { props: { line: aLine(), home: 'IDR' }, global: STUBS })
    await flushPromises()
    expect(shown.text()).toContain('This holding is no longer here')
    expect(shown.text()).not.toContain('Try again')
    expect(shown.emitted('changed')).toHaveLength(1)
  })
})
