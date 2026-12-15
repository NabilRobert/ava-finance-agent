// A holding's drawer (boards AsetDrawer, AsetDrawerEdit, AsetDrawerError): fields being
// typed survive a change to the dated amounts.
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
