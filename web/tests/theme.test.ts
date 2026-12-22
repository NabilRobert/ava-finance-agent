// The themes (MOT, DUN, DDO, FF4): the Account page's theme row, what it remembers, and the logo.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import AvaKite from '@/components/brand/AvaKite.vue'
import StyleRow from '@/components/account/StyleRow.vue'
import { savedStyle, showStyle } from '@/lib/preferences'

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
  it('is FF4 until one is picked, and a browser that had the classic ledger gets FF4', () => {
    expect(savedStyle()).toBe('ff4')
    localStorage.setItem('ava-style-picked', 'ledger')
    expect(savedStyle()).toBe('ff4')
  })

  it('moves every browser to FF4 once, whatever it had saved before FF4 was the default', () => {
    localStorage.setItem('ava-style', 'mot')
    expect(savedStyle()).toBe('ff4')
  })

  it('is not remembered just by opening the app, so a new default reaches that browser', () => {
    showStyle(savedStyle())
    expect(document.documentElement.dataset.style).toBe('ff4')
    expect(localStorage.getItem('ava-style-picked')).toBeNull()
  })

  it('offers the four themes, MOT first', () => {
    const names = mount(StyleRow)
      .findAll('[role=radio]')
      .map((option) => option.text())
    expect(names).toEqual(['MOT', 'DUN', 'DDO', 'FF4'])
  })

  it('picking a theme loads it, then marks the page, swaps the icon and is remembered', async () => {
    for (const [index, style] of ['dun', 'ddo', 'ff4', 'mot'].entries()) {
      await mount(StyleRow).findAll('[role=radio]')[(index + 1) % 4]!.trigger('click')
      await flushPromises() // the theme's tokens load first (lib/themes.ts)
      await vi.dynamicImportSettled()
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

describe('the sparkling stars', () => {
  // The theme files as written; Vite's ?raw import reads them as text.
  const themes = import.meta.glob<string>('../src/theme-*.css', { query: '?raw', import: 'default', eager: true })
  const fileOf = (style: string): string => themes[`../src/theme-${style}.css`]!

  it('are FF4 only: its page and cover each get an animated tile, in light and dark', () => {
    expect(fileOf('ff4').match(/--pattern-tile-animated:/g)).toHaveLength(3)
    expect(fileOf('ff4').match(/--pattern-tile-cover-animated:/g)).toHaveLength(3)
    for (const style of ['mot', 'dun', 'ddo']) expect(fileOf(style)).not.toContain('-animated:')
  })

  it('give each of the 36 stars its own slow beat, 6 to 12 seconds', () => {
    const tile = /--pattern-tile-animated: (url\([^;]+\));/.exec(fileOf('ff4'))![1]!
    const durations = [...decodeURIComponent(tile).matchAll(/animation-duration:([\d.]+)s/g)].map((match) =>
      Number(match[1]),
    )
    expect(durations).toHaveLength(36)
    expect(Math.min(...durations)).toBeGreaterThanOrEqual(6)
    expect(Math.max(...durations)).toBeLessThanOrEqual(12)
  })
})
