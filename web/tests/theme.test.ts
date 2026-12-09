// The themes (MOT, DUN, DDO, FF4): the Account page's theme row, what it remembers, and the logo.
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { defineComponent, h } from 'vue'
import AvaKite from '@/components/AvaKite.vue'
import StyleRow from '@/components/account/StyleRow.vue'
import { savedStyle } from '@/lib/preferences'

function favicon(): HTMLLinkElement {
  return document.head.querySelector<HTMLLinkElement>('link[rel="icon"]')!
}

beforeEach(() => {
  const icon = document.createElement('link')
  icon.rel = 'icon'
  icon.href = '/favicon-mot.svg'
  document.head.replaceChildren(icon)
})

afterEach(() => {
  localStorage.clear()
  document.documentElement.removeAttribute('data-style')
})

describe('the theme', () => {
  it('is MOT until one is picked, and a browser that had the classic ledger gets MOT', () => {
    expect(savedStyle()).toBe('mot')
    localStorage.setItem('ava-style', 'ledger')
    expect(savedStyle()).toBe('mot')
  })

  it('offers the four themes, MOT first', () => {
    const names = mount(StyleRow)
      .findAll('[role=radio]')
      .map((option) => option.text())
    expect(names).toEqual(['MOT', 'DUN', 'DDO', 'FF4'])
  })

  it('picking a theme marks the page, swaps the icon and is remembered', async () => {
    for (const [index, style] of ['dun', 'ddo', 'ff4', 'mot'].entries()) {
      await mount(StyleRow).findAll('[role=radio]')[(index + 1) % 4]!.trigger('click')
      expect(document.documentElement.dataset.style).toBe(style)
      expect(favicon().getAttribute('href')).toBe(`/favicon-${style}.svg`)
      expect(savedStyle()).toBe(style)
    }
  })
})

describe('the logo', () => {
  it('two on one page clip their own sun', () => {
    const twoLogos = defineComponent({ render: () => h('div', [h(AvaKite), h(AvaKite)]) })
    const ids = mount(twoLogos)
      .findAll('clipPath')
      .map((clip) => clip.attributes('id'))
    expect(ids).toHaveLength(2)
    expect(ids[0]).not.toBe(ids[1])
  })
})
