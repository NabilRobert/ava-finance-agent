// People's own categories on the web (D60): pickers offer them before the catch-all, as
// Yosan does, and they draw in their own colour family and icon everywhere.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Coffee, Tag } from 'lucide-vue-next'
import * as api from '@/lib/api'
import { categoriesFor, familyLook, lookOf } from '@/lib/categories'
import { categoryOptions } from '@/lib/columnFilters'
import { addCustomCategory, customCategories, loadCustomCategories } from '@/lib/customCategories'

const OWN = {
  custom: [
    { category_id: 'c1', name: 'Kopi Susu', direction: 'spending', colour: 'gold', icon: 'coffee' },
    { category_id: 'c2', name: 'Bonus', direction: 'income', colour: 'mint', icon: 'star' },
  ],
  colours: ['gold', 'mint'],
  icons: ['coffee', 'star'],
  max_custom: 20,
}

async function withOwn(): Promise<void> {
  vi.spyOn(api, 'getJson').mockResolvedValue(OWN)
  await loadCustomCategories(null)
}

afterEach(() => {
  customCategories.list = []
  vi.restoreAllMocks()
})

describe('the categories a picker offers', () => {
  it('puts a person’s own before the catch-all, by direction', async () => {
    await withOwn()
    expect(categoriesFor('spending').slice(-2)).toEqual(['Kopi Susu', 'Lainnya'])
    expect(categoriesFor('income')).toEqual(['Gaji', 'Bonus', 'Pemasukan Lain'])
  })

  it('is the built-ins alone for someone with none', () => {
    expect(categoriesFor('income')).toEqual(['Gaji', 'Pemasukan Lain'])
  })

  it('sorts a person’s own into the column filter’s checklist in Yosan’s order', async () => {
    await withOwn()
    const options = categoryOptions([], ['Bonus', 'Kopi Susu', 'Makan'])
    expect(options.map((option) => option.value)).toEqual(['Makan', 'Kopi Susu', 'Bonus'])
  })
})

describe('how a category draws', () => {
  it('draws a person’s own in its colour family and icon', async () => {
    await withOwn()
    const look = lookOf('Kopi Susu')
    expect(look.icon).toBe(Coffee)
    expect(look.swatch).toBe(familyLook('gold').swatch)
  })

  it('draws a name it doesn’t know as Lainnya', () => {
    expect(lookOf('Hilang').icon).toBe(Tag)
  })
})

describe('adding one', () => {
  // The category is made; a list that can't reload must not undo that (a retry gets name_taken).
  it('hands back the new category even when the list can’t reload after', async () => {
    const made = OWN.custom[0]!
    vi.spyOn(api, 'postJson').mockResolvedValue({ category: made })
    vi.spyOn(api, 'getJson').mockRejectedValue(new TypeError('Failed to fetch'))
    const fields = { name: made.name, direction: 'spending' as const, colour: made.colour, icon: made.icon }
    await expect(addCustomCategory(null, fields)).resolves.toEqual(made)
  })
})
