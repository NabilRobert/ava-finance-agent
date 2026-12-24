// What liquid means (D108): a new own kind named for stocks or a money-market fund shows its
// switch on until the person flips it, and an untouched switch leaves the answer to Yosan. The
// switches in Account and the drawer say what liquid means, in every language.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { i18n } from '@/i18n'
import en from '@/i18n/en/assets'
import id from '@/i18n/id/assets'
import ja from '@/i18n/ja/assets'
import * as api from '@/lib/api'
import { assetKindList } from '@/lib/assetKindList'
import { customKinds, loadCustomKinds, startsLiquid, type CustomKind } from '@/lib/customKinds'
import CategoryManager from '@/components/categories/CategoryManager.vue'
import HoldingDrawer from '@/components/assets/HoldingDrawer.vue'
import KindLiquidityList from '@/components/assets/KindLiquidityList.vue'
import namesTableText from './liquid_kind_names.json?raw'
import { aDetail, aLine } from './assetsFixtures'

// The names Yosan's own tests read too (tests/ava/holdings/test_liquid_definition.py).
const NAMES_TABLE = namesTable(JSON.parse(namesTableText) as unknown)
const t = i18n.global.t as (key: string, params?: Record<string, unknown>) => string
const LIQUID_NAMES = ['saham', 'rdpu', 'reksa dana pasar uang']
const MADE: CustomKind = { kind_id: 'k1', name: 'Saham', side: 'owned', colour: 'gold', icon: 'tag', is_liquid: true }

afterEach(() => vi.restoreAllMocks())

interface NamesTable {
  liquid_names: string[]
  starts_liquid: string[]
  starts_not_liquid: string[]
}

function namesOf(table: Record<string, unknown>, key: keyof NamesTable): string[] {
  const names = table[key]
  if (!Array.isArray(names) || !names.every((name) => typeof name === 'string')) throw new Error(`${key}: not names`)
  return names
}

function namesTable(read: unknown): NamesTable {
  if (typeof read !== 'object' || read === null) throw new Error('liquid_kind_names.json: not an object')
  const table = read as Record<string, unknown> // its keys are checked one by one
  return {
    liquid_names: namesOf(table, 'liquid_names'),
    starts_liquid: namesOf(table, 'starts_liquid'),
    starts_not_liquid: namesOf(table, 'starts_not_liquid'),
  }
}

async function editorFor(name: string) {
  vi.spyOn(api, 'getJson').mockResolvedValue({ custom: [], liquid_names: LIQUID_NAMES })
  Object.assign(customKinds, { list: [], colours: ['gold'], icons: ['tag'], maxCustom: 20, liquidNames: LIQUID_NAMES })
  const shown = mount(CategoryManager, { props: { adapter: assetKindList(t) } })
  await shown.get('[data-test=new-category]').trigger('click')
  await shown.get('[data-test=category-editor] input').setValue(name)
  return shown
}

const switchOf = (shown: Awaited<ReturnType<typeof editorFor>>) => shown.get('[data-test=own-switch] [role=switch]')

async function sentBy(shown: Awaited<ReturnType<typeof editorFor>>) {
  const post = vi.spyOn(api, 'postJson').mockResolvedValue({ kind: MADE })
  await shown.get('[data-test=category-editor]').trigger('submit')
  await flushPromises()
  return post.mock.calls[0]![1] as Record<string, unknown>
}

describe('a new kind starts as its name says', () => {
  it('reads each name in the shared table as Yosan does', () => {
    customKinds.liquidNames = NAMES_TABLE.liquid_names
    expect(NAMES_TABLE.starts_liquid.filter((name) => !startsLiquid(name))).toEqual([])
    expect(NAMES_TABLE.starts_not_liquid.filter(startsLiquid)).toEqual([])
  })

  it('learns the names from Yosan', async () => {
    vi.spyOn(api, 'getJson').mockResolvedValue({ liquid_names: ['株'] })
    await loadCustomKinds()
    expect(customKinds.liquidNames).toEqual(['株'])
  })

  it('shows a stocks name on, and leaves the answer to Yosan', async () => {
    const shown = await editorFor('saham')
    expect(switchOf(shown).attributes('aria-checked')).toBe('true')
    const sent = await sentBy(shown)
    expect(sent).toMatchObject({ name: 'Saham', side: 'owned' })
    expect(sent).not.toHaveProperty('is_liquid')
  })

  it('shows any other name off, and still sends no answer', async () => {
    const shown = await editorFor('tanah')
    expect(switchOf(shown).attributes('aria-checked')).toBe('false')
    expect(await sentBy(shown)).not.toHaveProperty('is_liquid')
  })

  it('follows the name as it is typed', async () => {
    const shown = await editorFor('tanah')
    await shown.get('[data-test=category-editor] input').setValue('rdpu')
    expect(switchOf(shown).attributes('aria-checked')).toBe('true')
  })

  it('sends the answer once the person flips it, and stops following the name', async () => {
    const shown = await editorFor('saham')
    await switchOf(shown).trigger('click')
    await shown.get('[data-test=category-editor] input').setValue('rdpu')
    expect(switchOf(shown).attributes('aria-checked')).toBe('false')
    expect(await sentBy(shown)).toMatchObject({ name: 'Rdpu', is_liquid: false })
  })
})

describe('the switches say what liquid means', () => {
  it("in Account's list of Yosan's kinds", () => {
    const list = mount(KindLiquidityList, { props: { rows: [] } })
    expect(list.get('[data-test=liquid-meaning]').text()).toBe(t('assets.liquid.meaning'))
    expect(list.get('[data-test=liquid-can-switch]').text()).toBe(t('assets.liquid.canSwitch'))
  })

  it("beside the editor's switch", async () => {
    const shown = await editorFor('saham')
    expect(shown.get('[data-test=own-switch]').text()).toContain(t('assets.liquid.meaning'))
  })

  it("in a holding's drawer", async () => {
    const detail = aDetail()
    vi.spyOn(api, 'getJson').mockResolvedValue(detail)
    const props = { line: detail.line ?? aLine(), home: 'IDR' as const }
    const drawer = mount(HoldingDrawer, { props, global: { stubs: { teleport: true } } })
    await flushPromises()
    expect(drawer.get('[data-test=holding-liquid] [data-test=liquid-meaning]').text()).toBe(t('assets.liquid.meaning'))
    expect(drawer.get('[data-test=holding-liquid] [data-test=liquid-can-switch]').text()).toBe(
      t('assets.liquid.canSwitch'),
    )
  })

  it('names the examples in id, en and ja', () => {
    expect(id.assets.liquid.meaning).toContain('reksa dana pasar uang')
    expect(en.assets.liquid.meaning).toContain('blue-chip stocks')
    expect(ja.assets.liquid.meaning).toContain('国債')
    expect([id, en, ja].every((each) => each.assets.liquid.canSwitch.length > 0)).toBe(true)
  })
})
