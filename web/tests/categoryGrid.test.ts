// The category picker (board Kategori) and panels opened over panels: the round-icon grid
// picks on a tap and moves on arrow keys without picking, and Escape closes only the top panel.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import CategoryGrid from '@/components/entries/CategoryGrid.vue'
import OverlayPanel from '@/components/ui/OverlayPanel.vue'

const CATEGORIES = ['Makan', 'Transport', 'Belanja']

function grid(chosen = 'Makan') {
  return mount(CategoryGrid, {
    props: { categories: CATEGORIES, label: 'Kategori', modelValue: chosen },
    attachTo: document.body,
  })
}

describe('the category grid', () => {
  it('marks the chosen category', () => {
    const radios = grid('Transport').findAll('[role=radio]')
    expect(radios.map((radio) => radio.attributes('aria-checked'))).toEqual(['false', 'true', 'false'])
  })

  it('picks a category on a tap', async () => {
    const shown = grid()
    await shown.get('[data-test=category-Belanja]').trigger('click')
    expect(shown.emitted('update:modelValue')).toEqual([['Belanja']])
    expect(shown.emitted('picked')).toEqual([['Belanja']])
  })

  it('moves the choice on arrow keys without picking, so a sheet stays open', async () => {
    const shown = grid()
    await shown.get('[data-test=category-Makan]').trigger('keydown', { key: 'ArrowRight' })
    expect(shown.emitted('update:modelValue')).toEqual([['Transport']])
    expect(shown.emitted('picked')).toBeUndefined()
  })

  it('wraps from the last category back to the first', async () => {
    const shown = grid('Belanja')
    await shown.get('[data-test=category-Belanja]').trigger('keydown', { key: 'ArrowRight' })
    expect(shown.emitted('update:modelValue')).toEqual([['Makan']])
  })

  it('wraps from the first category back to the last', async () => {
    const shown = grid('Makan')
    await shown.get('[data-test=category-Makan]').trigger('keydown', { key: 'ArrowLeft' })
    expect(shown.emitted('update:modelValue')).toEqual([['Belanja']])
  })
})

describe('a panel over a panel', () => {
  it('closes only the top one on Escape', async () => {
    const closed: string[] = []
    const isTopOpen = ref(true)
    const Stack = defineComponent(
      () => () =>
        h(OverlayPanel, { label: 'drawer', onClose: () => closed.push('drawer') }, () =>
          isTopOpen.value
            ? h(OverlayPanel, { label: 'picker', kind: 'sheet', onClose: () => closed.push('picker') })
            : null,
        ),
    )
    const shown = mount(Stack, { attachTo: document.body })
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(closed).toEqual(['picker'])
    isTopOpen.value = false
    await shown.vm.$nextTick()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    expect(closed).toEqual(['picker', 'drawer'])
    shown.unmount()
  })
})
