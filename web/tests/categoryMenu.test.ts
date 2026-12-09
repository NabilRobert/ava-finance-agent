// The ledger's category menu from the keyboard (board DesktopCategoryMenu): focus starts on
// the entry's category, the arrow keys move it and wrap, End jumps to the last, and Escape
// closes the menu.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import CategoryMenu from '@/components/entries/CategoryMenu.vue'
import type { Entry } from '@/lib/types'

const ENTRY = {
  entry_id: 'e1',
  transaction_name: 'kopi susu',
  amount_minor: 35_000,
  currency: 'IDR',
  direction: 'spending',
  category: 'Transport',
  occurred_on: '2026-12-09',
} as Entry

function menu() {
  return mount(CategoryMenu, { props: { entry: ENTRY, businessId: null }, attachTo: document.body })
}

function focusedText(): string {
  return (document.activeElement as HTMLElement).textContent?.trim() ?? ''
}

afterEach(() => {
  document.body.innerHTML = ''
})

describe('the category menu from the keyboard', () => {
  it('starts on the entry’s category', () => {
    menu()
    expect(focusedText()).toBe('Transport')
  })

  it('moves down on the arrow key', async () => {
    const shown = menu()
    const items = shown.findAll('[role=menuitemradio]')
    const at = items.findIndex((item) => item.text() === 'Transport')
    await shown.get('[role=menu]').trigger('keydown', { key: 'ArrowDown' })
    expect(focusedText()).toBe(items[at + 1]!.text())
  })

  it('wraps from the first up to the last', async () => {
    const shown = menu()
    const items = shown.findAll('[role=menuitemradio]')
    ;(items[0]!.element as HTMLElement).focus()
    await shown.get('[role=menu]').trigger('keydown', { key: 'ArrowUp' })
    expect(focusedText()).toBe(items.at(-1)!.text())
  })

  it('closes on Escape', async () => {
    const shown = menu()
    await shown.get('[role=menu]').trigger('keydown', { key: 'Escape' })
    expect(shown.emitted('close')).toHaveLength(1)
  })
})
