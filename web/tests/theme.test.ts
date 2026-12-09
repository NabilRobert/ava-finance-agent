// The themes (MOT, DUN): the Account page's theme row, what it remembers, and the logo.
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
  icon.href = '/favicon.svg'
  document.head.replaceChildren(icon)
})

afterEach(() => {
  localStorage.clear()
  document.documentElement.removeAttribute('data-style')
})

describe('the theme', () => {
  it('is the classic ledger until one is picked', () => {
    expect(savedStyle()).toBe('ledger')
    localStorage.setItem('ava-style', 'neon')
    expect(savedStyle()).toBe('ledger')
  })

  it('picking MOT marks the page, swaps the icon and is remembered', async () => {
    const mot = mount(StyleRow).findAll('[role=radio]')[1]!
    expect(mot.text()).toBe('MOT')
    await mot.trigger('click')
    expect(document.documentElement.dataset.style).toBe('mot')
    expect(favicon().getAttribute('href')).toBe('/favicon-mot.svg')
    expect(savedStyle()).toBe('mot')
  })

  it('picking DUN marks the page with its own name and icon', async () => {
    const dun = mount(StyleRow).findAll('[role=radio]')[2]!
    expect(dun.text()).toBe('DUN')
    await dun.trigger('click')
    expect(document.documentElement.dataset.style).toBe('dun')
    expect(favicon().getAttribute('href')).toBe('/favicon-dun.svg')
    expect(savedStyle()).toBe('dun')
  })

  it('picking Classic again takes the mark off', async () => {
    localStorage.setItem('ava-style', 'mot')
    document.documentElement.setAttribute('data-style', 'mot')
    const classic = mount(StyleRow).findAll('[role=radio]')[0]!
    await classic.trigger('click')
    expect(document.documentElement.hasAttribute('data-style')).toBe(false)
    expect(favicon().getAttribute('href')).toBe('/favicon.svg')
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
