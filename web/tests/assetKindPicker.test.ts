// A person's own asset kinds where holdings are picked and shown (D61): the Add sheet offers
// the side's own kinds after the fixed ones and sends the picked one's id with a listed
// currency; the drawer offers them only for a currency; the breakdown and the rows show a
// custom kind by its name, colour and icon, as a kind of its own.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { customKinds, type CustomKind } from '@/lib/customKinds'
import type { HoldingKind } from '@/lib/holdingKinds'
import AddHoldingSheet from '@/components/assets/AddHoldingSheet.vue'
import HoldingEditFields from '@/components/assets/HoldingEditFields.vue'
import HoldingRow from '@/components/assets/HoldingRow.vue'
import KindBreakdown from '@/components/assets/KindBreakdown.vue'
import { aLine, aWorth } from './assetsFixtures'

const SAHAM: CustomKind = {
  kind_id: 'k1',
  name: 'Saham',
  side: 'owned',
  colour: 'blue',
  icon: 'trending-up',
  is_liquid: false,
}
const PAYLATER: CustomKind = {
  kind_id: 'k3',
  name: 'Paylater',
  side: 'owed',
  colour: 'red',
  icon: 'credit-card',
  is_liquid: false,
}
const STUBS = { stubs: { teleport: true } }

afterEach(() => {
  customKinds.list = []
  vi.restoreAllMocks()
})

function addSheet() {
  Object.assign(customKinds, { list: [SAHAM, PAYLATER], colours: ['gold'], icons: ['tag'], maxCustom: 20 })
  return mount(AddHoldingSheet, { props: { home: 'IDR', lines: [] }, global: STUBS })
}

describe('the Add sheet’s kinds', () => {
  it('end with the side’s own kinds, after the fixed ones', () => {
    const chips = addSheet()
      .findAll('[role=radiogroup] [role=radio]')
      .map((chip) => chip.attributes('data-test'))
    expect(chips.at(-1)).toBe('kind-k1')
    expect(chips).toContain('kind-other')
    expect(chips).not.toContain('kind-k3')
  })

  it('sends a custom kind’s id as kind other, in a listed currency', async () => {
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({})
    const sheet = addSheet()
    await sheet.get('[data-test=kind-gold]').trigger('click') // grams of gold first
    await sheet.get('[data-test=kind-k1]').trigger('click')
    await sheet.get('[data-test=holding-name]').setValue('BBCA')
    await sheet.get('[data-test=holding-amount]').setValue('15000000')
    await sheet.get('form').trigger('submit')
    await flushPromises()
    expect(post.mock.calls[0]![1]).toMatchObject({ kind: 'other', custom_kind_id: 'k1', unit: 'IDR' })
  })

  it('lets go of an owned kind when the side turns to owed', async () => {
    const post = vi.spyOn(api, 'postJson')
    const sheet = addSheet()
    await sheet.get('[data-test=kind-k1]').trigger('click')
    await sheet
      .findAll('[role=radio]')
      .find((option) => option.text() === 'Owed')!
      .trigger('click')
    await sheet.get('[data-test=holding-name]').setValue('Shopee')
    await sheet.get('[data-test=holding-amount]').setValue('500000')
    await sheet.get('form').trigger('submit')
    expect(sheet.find('[data-test=kind-k3]').exists()).toBe(true)
    expect(sheet.text()).toContain('Pick a kind.')
    expect(post).not.toHaveBeenCalled()
  })

  it('ends with “+ New kind”', () => {
    expect(addSheet().get('[data-test=quick-category-open]').text()).toBe('New kind')
  })
})

describe('the drawer’s kinds', () => {
  function fields(unit: string, kind: HoldingKind, customKindId = '') {
    const form = {
      name: 'BBCA',
      kind,
      customKindId,
      purchasePrice: '',
      purchaseCurrency: 'IDR',
      purchaseOn: '',
      yearlyRate: '',
      description: '',
    }
    const props = { modelValue: form, unit, home: 'IDR', side: 'owned' as const, customKinds: [SAHAM], errors: {} }
    return mount(HoldingEditFields, { props })
  }

  async function offered(shown: ReturnType<typeof fields>): Promise<string[]> {
    await shown.get('[aria-expanded]').trigger('click')
    return shown.findAll('[role=option]').map((option) => option.text())
  }

  it('name the holding’s own kind', () => {
    expect(fields('IDR', 'other', 'k1').get('[aria-expanded]').attributes('aria-label')).toBe('Kind: Saham')
  })

  it('offer the side’s own kinds for a currency, and pick one as kind other', async () => {
    const shown = fields('IDR', 'savings')
    expect(await offered(shown)).toContain('Saham')
    await shown
      .findAll('[role=option]')
      .find((option) => option.text() === 'Saham')!
      .trigger('click')
    expect(shown.emitted('update:modelValue')![0]![0]).toMatchObject({ kind: 'other', customKindId: 'k1' })
  })

  it('leave own kinds out for grams of gold', async () => {
    expect(await offered(fields('XAU', 'gold'))).toEqual(['Gold'])
  })
})

describe('a custom kind on the Assets page', () => {
  const worth = aWorth(
    [
      aLine({
        holding_id: 'a',
        kind: 'other',
        custom_kind_id: 'k1',
        name: 'BBCA',
        amount_minor: 15_000_000,
        value: 15_000_000,
      }),
      aLine({ holding_id: 'b', kind: 'other', custom_kind_id: 'k1', name: 'TLKM', value: 5_000_000 }),
      aLine({ holding_id: 'c', kind: 'other', name: 'Watch', value: 1_000_000 }),
      aLine({ holding_id: 'd', side: 'owed', kind: 'other', custom_kind_id: 'k3', name: 'Shopee', value: 500_000 }),
    ],
    [SAHAM, PAYLATER],
  )

  it('is its own row in the breakdown, by its name and in its colour', () => {
    const row = mount(KindBreakdown, { props: { worth } }).get('[data-test=kind-k1]')
    expect(row.text()).toContain('Saham')
    expect(row.text()).toContain('Rp20.000.000')
    expect(row.get('span').attributes('style')).toContain('var(--chart-brand)')
  })

  it('leaves Other to the holdings of no kind of their own', () => {
    expect(mount(KindBreakdown, { props: { worth } }).get('[data-test=kind-other]').text()).toContain('Rp1.000.000')
  })

  it('names a holding’s row by its kind', () => {
    const props = { line: worth.lines[0]!, currency: 'IDR' as const, customKinds: worth.custom_kinds }
    expect(mount(HoldingRow, { props }).text()).toContain('Saham · Rp15.000.000')
  })
})
