// Every theme, in light and in dark, keeps the text pairings the components draw readable:
// WCAG AA, 4.5:1 for body text and 3:1 for large figures (the pending count, the bars'
// gold). Read straight from the generated theme files (theme-*.css, as raw text), so a
// change to a theme's table that breaks a pairing fails here.
import { describe, expect, it } from 'vitest'
import ddo from '@/theme-ddo.css?raw'
import dun from '@/theme-dun.css?raw'
import ff4 from '@/theme-ff4.css?raw'
import mot from '@/theme-mot.css?raw'

const THEME_CSS = { mot, dun, ddo, ff4 }
const THEMES = Object.keys(THEME_CSS) as (keyof typeof THEME_CSS)[]
const BODY = 4.5
const LARGE = 3

// [text, background, least contrast]: each pairing a component draws.
const PAIRINGS: [string, string, number][] = [
  ['ink', 'page', BODY],
  ['ink', 'card', BODY],
  ['ink', 'sunk', BODY],
  ['muted', 'page', BODY],
  ['muted', 'card', BODY],
  ['muted', 'sunk', BODY],
  ['brand-ink', 'card', BODY],
  ['plum-ink', 'card', BODY],
  ['neg', 'card', BODY],
  ['pos', 'card', BODY],
  ['on-brand', 'color-brand', BODY],
  ['color-on-brand-muted', 'color-brand', BODY],
  ['color-mint', 'color-brand', BODY],
  ['neg-on-brand', 'color-brand', BODY],
  ['gold', 'color-brand', LARGE],
  ['on-accent', 'color-plum', BODY],
  ['on-gold', 'gold', BODY],
  ['on-gold', 'color-mint', BODY],
  ['on-gold', 'color-blush', BODY],
  ['on-gold', 'color-teal', LARGE],
  ['card', 'cat-teal-ink', BODY],
  ...(['gold', 'teal', 'red', 'blue', 'pink', 'mint'] as const).map((cat): [string, string, number] => [
    `cat-${cat}-ink`,
    `cat-${cat}-tint`,
    BODY,
  ]),
]

type Tokens = Map<string, string>

function tokensIn(block: string): Tokens {
  const tokens: Tokens = new Map()
  for (const match of block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})\b/gi)) tokens.set(match[1]!, match[2]!)
  return tokens
}

// The light tokens, and the dark ones laid over them (the [data-theme='dark'] block).
function themeTokens(name: keyof typeof THEME_CSS): { light: Tokens; dark: Tokens } {
  const css = THEME_CSS[name]
  const lightBlock = css.slice(css.indexOf(`:root[data-style='${name}'] {`), css.indexOf('@media'))
  const darkBlock = css.slice(css.indexOf(`:root[data-style='${name}'][data-theme='dark'] {`))
  const light = tokensIn(lightBlock)
  return { light, dark: new Map([...light, ...tokensIn(darkBlock)]) }
}

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255)
  const [r, g, b] = channels.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!
}

function contrast(one: string, other: string): number {
  const [light, dark] = [luminance(one), luminance(other)].sort((a, b) => b - a)
  return (light! + 0.05) / (dark! + 0.05)
}

function failures(tokens: Tokens): string[] {
  const failed: string[] = []
  for (const [text, background, least] of PAIRINGS) {
    const [fore, back] = [tokens.get(text), tokens.get(background)]
    if (!fore || !back) {
      failed.push(`${text} on ${background}: a token is missing`)
      continue
    }
    const ratio = contrast(fore, back)
    if (ratio < least) failed.push(`${text} on ${background}: ${ratio.toFixed(2)} < ${least}`)
  }
  return failed
}

describe.each(THEMES)('the %s theme', (name) => {
  const { light, dark } = themeTokens(name)

  it('is readable in light', () => {
    expect(failures(light)).toEqual([])
  })

  it('is readable in dark', () => {
    expect(failures(dark)).toEqual([])
  })
})
