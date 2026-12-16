// Account's "Your categories" (D60): adding one sends the name as Yosan will store it, a
// refusal is said in words, and deleting asks where the entries go, the catch-all first.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { customCategories, type CustomCategory } from '@/lib/customCategories'
import CategoryManager from '@/components/categories/CategoryManager.vue'

const KOPI = { category_id: 'c1', name: 'Kopi Susu', direction: 'spending', colour: 'gold', icon: 'coffee' } as const
const JAJAN = { ...KOPI, category_id: 'c2', name: 'Jajan Anak' }

function manager(list: CustomCategory[] = [KOPI]) {
  Object.assign(customCategories, {
    list: [...list],
    colours: ['gold', 'teal'],
    icons: ['tag', 'coffee'],
    maxCustom: 20,
  })
  vi.spyOn(api, 'getJson').mockResolvedValue({
    custom: list,
    colours: ['gold', 'teal'],
    icons: ['tag', 'coffee'],
    max_custom: 20,
  })
  return mount(CategoryManager, { props: { businessId: null } })
}

afterEach(() => {
  customCategories.list = []
  vi.restoreAllMocks()
})

describe('your categories on Account', () => {
  it('is the entries’ categories, with their directions, when given only a business id', () => {
    const shown = manager()
    expect(shown.get('h2').text()).toBe('Your categories')
    expect(shown.text()).toContain('Kopi Susu')
    expect(shown.text()).toContain('Spending')
  })

  it('adds one under the name as Yosan will store it', async () => {
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({ category: KOPI })
    const shown = manager([])
    await shown.get('[data-test=new-category]').trigger('click')
    await shown.get('[data-test=category-editor] input').setValue('jajan  ANAK')
    await shown.get('[data-test=category-editor]').trigger('submit')
    await flushPromises()
    expect(post.mock.calls[0]![1]).toMatchObject({
      name: 'Jajan Anak',
      direction: 'spending',
      colour: 'gold',
      icon: 'tag',
    })
  })

  it('says why Yosan refused a name', async () => {
    vi.spyOn(api, 'postJson').mockRejectedValue(new api.ApiError(409, 'name_taken', { detail: 'name_taken' }))
    const shown = manager()
    await shown.get('[data-test=new-category]').trigger('click')
    await shown.get('[data-test=category-editor] input').setValue('kopi susu')
    await shown.get('[data-test=category-editor]').trigger('submit')
    await flushPromises()
    expect(shown.get('[role=alert]').text()).toBe('You already have a category with that name.')
  })

  it('says a name that looks like a card number is refused', async () => {
    const refused = new api.ApiError(422, 'sensitive_number', { detail: 'sensitive_number' })
    vi.spyOn(api, 'postJson').mockRejectedValue(refused)
    const shown = manager()
    await shown.get('[data-test=new-category]').trigger('click')
    await shown.get('[data-test=category-editor] input').setValue('kartu 4111111111111111')
    await shown.get('[data-test=category-editor]').trigger('submit')
    await flushPromises()
    expect(shown.get('[role=alert]').text()).toContain('card number')
  })

  it('names each icon in words for a screen reader, not by its code name', async () => {
    const shown = manager()
    await shown.get('[data-test=new-category]').trigger('click')
    const icons = shown.findAll('[role=radiogroup][aria-label=Icon] [role=radio]')
    expect(icons.map((icon) => icon.attributes('aria-label'))).toEqual(['Tag', 'Coffee'])
  })

  it('keeps another one’s editor open when the first one’s save finishes', async () => {
    let finishSave: (value: unknown) => void = () => undefined
    vi.spyOn(api, 'patchJson').mockReturnValue(new Promise((resolve) => (finishSave = resolve)))
    const shown = manager([KOPI, JAJAN])
    await shown.get('[aria-label="Change Kopi Susu"]').trigger('click')
    await shown.get('[data-test=category-editor]').trigger('submit')
    await shown.get('[aria-label="Change Jajan Anak"]').trigger('click')
    finishSave({})
    await flushPromises()
    expect(shown.get('[data-test=category-editor] input').element).toHaveProperty('value', 'Jajan Anak')
  })

  it('deletes one after asking where its entries go, Lainnya first', async () => {
    const remove = vi.spyOn(api, 'deleteJson').mockResolvedValue({ moved: 3 })
    const shown = manager()
    await shown.get('[data-test=delete-category]').trigger('click')
    const offered = shown.findAll('[data-test=delete-category-form] option').map((option) => option.text())
    await shown.get('[data-test=delete-category-form]').trigger('submit')
    await flushPromises()
    expect(offered).not.toContain('Kopi Susu')
    expect(remove.mock.calls[0]).toEqual(['/api/categories/c1', { move_to: 'Lainnya' }])
  })
})
