// "+ New category" at the end of a picker (D60): a name is enough; the category is made for
// the entry's direction with the next colour and the tag icon, and handed back to file under.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { customCategories } from '@/lib/customCategories'
import QuickAddCategory from '@/components/categories/QuickAddCategory.vue'

afterEach(() => {
  customCategories.list = []
  vi.restoreAllMocks()
})

describe('making a category from a picker', () => {
  it('makes it for the entry’s direction and hands back the stored name', async () => {
    Object.assign(customCategories, { list: [], colours: ['gold', 'teal'], icons: ['tag'], maxCustom: 20 })
    const made = { category_id: 'c1', name: 'Bonus Tahunan', direction: 'income', colour: 'gold', icon: 'tag' }
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({ category: made })
    vi.spyOn(api, 'getJson').mockResolvedValue({ custom: [made] })
    const picker = mount(QuickAddCategory, { props: { direction: 'income', businessId: null } })
    await picker.get('[data-test=quick-category-open]').trigger('click')
    await picker.get('[data-test=quick-category] input').setValue('bonus tahunan')
    await picker.get('[data-test=quick-category-add]').trigger('click')
    await flushPromises()
    expect(post.mock.calls[0]![1]).toMatchObject({
      name: 'bonus tahunan',
      direction: 'income',
      colour: 'gold',
      icon: 'tag',
    })
    expect(picker.emitted('added')).toEqual([['Bonus Tahunan']])
  })

  it('isn’t offered once the limit is reached', () => {
    Object.assign(customCategories, { list: [{ category_id: 'c1' }], colours: ['gold'], icons: ['tag'], maxCustom: 1 })
    const picker = mount(QuickAddCategory, { props: { direction: 'spending', businessId: null } })
    expect(picker.find('[data-test=quick-category-open]').exists()).toBe(false)
  })
})
