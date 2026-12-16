// A holding's drawer (boards AsetDrawer, AsetDrawerEdit, AsetDrawerError): fields being
// typed survive a change to the dated amounts, and a holding gone elsewhere says so.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import AmountHistory from '@/components/assets/AmountHistory.vue'
import CloseHoldingPanel from '@/components/assets/CloseHoldingPanel.vue'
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
  vi.useRealTimers()
})

// A drawer opened late one evening and used again just after midnight.
const LATE_EVENING = new Date('2026-12-14T23:59:00')
const AFTER_MIDNIGHT = new Date('2026-12-15T00:01:00')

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

describe('a drawer left open past midnight', () => {
  it('takes a new amount dated today, and lets the day go up to today', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(LATE_EVENING)
    const props = { amounts: GOLD.amounts, unit: GOLD.unit, addedOn: GOLD.added_on, busy: false }
    const history = mount(AmountHistory, { props })
    vi.setSystemTime(AFTER_MIDNIGHT)
    await history.get('[data-test=new-amount]').trigger('click')
    await history.get('[data-test=amount-value]').setValue('7.25')
    await history.get('[data-test=amount-save]').trigger('click')
    expect(history.emitted('add')?.[0]?.[0]).toMatchObject({ on_day: '2026-12-15' })
    expect(history.get('[data-test=amount-day]').attributes('max')).toBe('2026-12-15')
  })

  it('closes on today unless another day was picked, and lets the day go up to today', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(LATE_EVENING)
    const panel = mount(CloseHoldingPanel, { props: { name: GOLD.name, addedOn: GOLD.added_on, busy: false } })
    vi.setSystemTime(AFTER_MIDNIGHT)
    await panel.get('[data-test=closed-on]').trigger('focus')
    expect(panel.get('[data-test=closed-on]').attributes('max')).toBe('2026-12-15')
    await panel.get('[data-test=confirm-close]').trigger('click')
    expect(panel.emitted('confirm')?.[0]).toEqual(['2026-12-15'])
  })

  it('keeps a closing day the person picked', async () => {
    const panel = mount(CloseHoldingPanel, { props: { name: GOLD.name, addedOn: GOLD.added_on, busy: false } })
    await panel.get('[data-test=closed-on]').setValue(GOLD.added_on)
    await panel.get('[data-test=confirm-close]').trigger('click')
    expect(panel.emitted('confirm')?.[0]).toEqual([GOLD.added_on])
  })
})
