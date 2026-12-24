// A person's own asset kinds on Account and in the pickers (D61): D60's category manager and
// quick add, given the kinds' adapter, send to /api/assets/kinds with the kind's side, offer a
// deleted kind's holdings Lainnya first (never a priced kind or the other side's), say
// Yosan's refusals about kinds in words, and hand a picker the new kind's id.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { i18n } from '@/i18n'
import * as api from '@/lib/api'
import { assetKindList } from '@/lib/assetKindList'
import { assetsState } from '@/lib/assets'
import { customKinds, type CustomKind } from '@/lib/customKinds'
import { problemOf } from '@/lib/holdingForm'
import AssetsAccountSection from '@/components/assets/AssetsAccountSection.vue'
import CategoryManager from '@/components/categories/CategoryManager.vue'
import QuickAddCategory from '@/components/categories/QuickAddCategory.vue'

const t = i18n.global.t as (key: string, params?: Record<string, unknown>) => string
const SAHAM: CustomKind = {
  kind_id: 'k1',
  name: 'Saham',
  side: 'owned',
  colour: 'blue',
  icon: 'trending-up',
  is_liquid: false,
}
const KRIPTO: CustomKind = {
  kind_id: 'k2',
  name: 'Kripto',
  side: 'owned',
  colour: 'gold',
  icon: 'bitcoin',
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
const FIXED = {
  owned: [
    'cash',
    'savings',
    'e_wallet',
    'foreign_currency',
    'gold',
    'silver',
    'property',
    'vehicle',
    'owed_to_me',
    'other',
  ],
  owed: ['loan', 'other'],
}

function kindsAre(list: CustomKind[], maxCustom = 20): void {
  const answer = {
    fixed: FIXED,
    custom: list,
    colours: ['gold', 'blue'],
    icons: ['tag', 'trending-up'],
    max_custom: maxCustom,
  }
  vi.spyOn(api, 'getJson').mockResolvedValue(answer)
  Object.assign(customKinds, {
    list: [...list],
    fixed: FIXED,
    colours: answer.colours,
    icons: answer.icons,
    maxCustom,
  })
}

function manager(list: CustomKind[] = [SAHAM, KRIPTO, PAYLATER]) {
  kindsAre(list)
  return mount(CategoryManager, { props: { adapter: assetKindList(t) } })
}

afterEach(() => {
  customKinds.list = []
  customKinds.hasFailed = false
  vi.restoreAllMocks()
})

describe('your asset kinds on Account', () => {
  it('lists them under their own title, each with its side', () => {
    const shown = manager()
    expect(shown.get('h2').text()).toBe('Your asset kinds')
    expect(shown.text()).toContain('Paylater')
    expect(shown.text()).toContain('Owed')
  })

  it('adds one for the side chosen, under the name as Yosan will store it', async () => {
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({ kind: PAYLATER })
    const shown = manager([])
    await shown.get('[data-test=new-category]').trigger('click')
    await shown.get('[data-test=category-editor] input').setValue('reksa   DANA')
    await shown.findAll('[data-test=category-editor] [role=radio]')[1]!.trigger('click') // Owed
    await shown.get('[data-test=category-editor]').trigger('submit')
    await flushPromises()
    expect(post.mock.calls[0]).toEqual([
      '/api/assets/kinds',
      { name: 'Reksa Dana', side: 'owed', colour: 'gold', icon: 'tag' }, // no answer: Yosan's default (D108)
    ])
  })

  it('says why Yosan refused a name', async () => {
    vi.spyOn(api, 'postJson').mockRejectedValue(new api.ApiError(422, 'name_is_fixed'))
    const shown = manager()
    await shown.get('[data-test=new-category]').trigger('click')
    await shown.get('[data-test=category-editor] input').setValue('emas')
    await shown.get('[data-test=category-editor]').trigger('submit')
    await flushPromises()
    expect(shown.get('[role=alert]').text()).toBe('That name is one of Yosan’s own kinds.')
  })

  it('offers its holdings Lainnya first, then unpriced kinds and own kinds of its side', async () => {
    const shown = manager()
    await shown.findAll('[data-test=delete-category]')[0]!.trigger('click')
    const offered = shown.findAll('[data-test=delete-category-form] option').map((option) => option.text())
    expect(offered[0]).toBe('Other')
    expect(offered).toContain('Kripto')
    expect(offered).not.toContain('Saham')
    expect(offered).not.toContain('Gold')
    expect(offered).not.toContain('Loans & debts') // an owed kind
    expect(offered).not.toContain('Paylater')
  })

  it('deletes one, moving its holdings to Lainnya unless told otherwise', async () => {
    const remove = vi.spyOn(api, 'deleteJson').mockResolvedValue({ moved: 2 })
    const shown = manager()
    await shown.findAll('[data-test=delete-category]')[0]!.trigger('click')
    await shown.get('[data-test=delete-category-form]').trigger('submit')
    await flushPromises()
    expect(remove.mock.calls[0]).toEqual(['/api/assets/kinds/k1', { move_to: 'other' }])
  })
})

describe('a kind deleted elsewhere', () => {
  it('says it is gone, in words, and drops it from the list', async () => {
    const shown = manager()
    const reloaded = { fixed: FIXED, custom: [KRIPTO, PAYLATER], colours: ['gold'], icons: ['tag'], max_custom: 20 }
    vi.spyOn(api, 'getJson').mockResolvedValue(reloaded)
    vi.spyOn(api, 'deleteJson').mockRejectedValue(new api.ApiError(404, "no such asset kind of this person's"))
    await shown.findAll('[data-test=delete-category]')[0]!.trigger('click')
    await shown.get('[data-test=delete-category-form]').trigger('submit')
    await flushPromises()
    expect(shown.get('[role=alert]').text()).toBe('That kind was already deleted, maybe on another device.')
    expect(shown.text()).not.toContain('Saham')
  })
})

describe('your asset kinds when they can’t load', () => {
  it('says so with a retry, instead of a list of none with no way to add', async () => {
    vi.spyOn(api, 'getJson').mockRejectedValue(new TypeError('Failed to fetch'))
    customKinds.maxCustom = 0 // never loaded, as on a first visit
    const on = { is_on: true, notice_version: 1, chosen_at: '2026-12-14T03:00:00Z', channel: 'web' }
    assetsState.choice = on as typeof assetsState.choice
    const section = mount(AssetsAccountSection, { global: { stubs: { teleport: true, RouterLink: true } } })
    await flushPromises()
    assetsState.choice = null
    expect(section.text()).not.toContain('0 of 0')
    expect(section.text()).toContain('Try again')
  })
})

describe('making a kind from a picker', () => {
  it('makes it for the holding’s side and hands back its id', async () => {
    kindsAre([SAHAM])
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({ kind: PAYLATER })
    const picker = mount(QuickAddCategory, { props: { direction: 'owed', adapter: assetKindList(t) } })
    expect(picker.text()).toContain('New kind')
    await picker.get('[data-test=quick-category-open]').trigger('click')
    await picker.get('[data-test=quick-category] input').setValue('paylater')
    await picker.get('[data-test=quick-category-add]').trigger('click')
    await flushPromises()
    expect(post.mock.calls[0]![1]).toEqual({
      name: 'paylater',
      side: 'owed',
      colour: 'blue',
      icon: 'tag',
    }) // no liquid answer: Yosan's default for the name decides (D108)
    expect(picker.emitted('added')).toEqual([['k3']])
  })

  // The kind is made; a list that can't reload must not undo that (a retry gets name_taken).
  it('hands back the new kind even when the list can’t reload after', async () => {
    kindsAre([SAHAM])
    vi.spyOn(api, 'getJson').mockRejectedValue(new TypeError('Failed to fetch'))
    vi.spyOn(api, 'postJson').mockResolvedValue({ kind: PAYLATER })
    const picker = mount(QuickAddCategory, { props: { direction: 'owed', adapter: assetKindList(t) } })
    await picker.get('[data-test=quick-category-open]').trigger('click')
    await picker.get('[data-test=quick-category] input').setValue('paylater')
    await picker.get('[data-test=quick-category-add]').trigger('click')
    await flushPromises()
    expect(picker.emitted('added')).toEqual([['k3']])
  })

  it('isn’t offered once the limit is reached', () => {
    kindsAre([SAHAM], 1)
    const picker = mount(QuickAddCategory, { props: { direction: 'owned', adapter: assetKindList(t) } })
    expect(picker.find('[data-test=quick-category-open]').exists()).toBe(false)
  })
})

describe("Yosan's refusals about a holding's kind", () => {
  it('land on the kind', () => {
    expect(problemOf(new api.ApiError(422, 'kind_not_for_side'))).toEqual({
      field: 'kind',
      message: 'That kind is for the other side. Pick one for this side.',
    })
  })
})

describe('whether an own kind is liquid (D95)', () => {
  it('asks an owned kind, off at first, and sends the answer', async () => {
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({ kind: SAHAM })
    const shown = manager([])
    await shown.get('[data-test=new-category]').trigger('click')
    await shown.get('[data-test=category-editor] input').setValue('saham')
    const toggle = shown.get('[data-test=own-switch] [role=switch]')
    expect(toggle.attributes('aria-checked')).toBe('false')
    await toggle.trigger('click')
    await shown.get('[data-test=category-editor]').trigger('submit')
    await flushPromises()
    expect(post.mock.calls[0]![1]).toMatchObject({ name: 'Saham', side: 'owned', is_liquid: true })
  })

  it('asks an owed kind nothing, as a debt is never liquid', async () => {
    const shown = manager([])
    await shown.get('[data-test=new-category]').trigger('click')
    await shown.findAll('[data-test=category-editor] [role=radio]')[1]!.trigger('click') // Owed
    expect(shown.find('[data-test=own-switch]').exists()).toBe(false)
  })

  it('changes an existing kind to liquid', async () => {
    const patch = vi.spyOn(api, 'patchJson').mockResolvedValue({ kind: { ...SAHAM, is_liquid: true } })
    const shown = manager()
    await shown.get(`[aria-label="${t('categories.edit', { name: 'Saham' })}"]`).trigger('click')
    await shown.get('[data-test=own-switch] [role=switch]').trigger('click')
    await shown.get('[data-test=category-editor]').trigger('submit')
    await flushPromises()
    expect(patch.mock.calls[0]).toEqual([
      '/api/assets/kinds/k1',
      { name: 'Saham', colour: 'blue', icon: 'trending-up', is_liquid: true },
    ])
  })
})
