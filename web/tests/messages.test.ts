// The interface's messages (D41): English and Japanese have every key Indonesian has, none
// left empty, since Indonesian is the fallback and a missing key would show it silently;
// and every key the code asks for exists, since vue-i18n's t() takes any string.
import { describe, expect, it } from 'vitest'
import en from '@/i18n/en'
import id from '@/i18n/id'
import ja from '@/i18n/ja'
import { CUSTOM_ICONS } from '@/lib/categories'
import { KIND_ICONS } from '@/lib/customKinds'
import { OWN_LIST_PROBLEMS } from '@/lib/ownLists'

// ["home.greeting.morning", "Good morning"], … for every message in a message tree.
function messagesOf(tree: object, prefix = ''): [string, string][] {
  const messages: [string, string][] = []
  for (const [key, value] of Object.entries(tree)) {
    const path = `${prefix}${key}`
    if (typeof value === 'object' && value !== null) messages.push(...messagesOf(value as object, `${path}.`))
    else messages.push([path, String(value)])
  }
  return messages
}
const keysOf = (tree: object): string[] => messagesOf(tree).map(([key]) => key)

describe.each([
  ['English', en],
  ['Japanese', ja],
])('the %s messages', (_language, messages) => {
  it('have every key the Indonesian ones have, and no other', () => {
    expect(keysOf(messages).sort()).toEqual(keysOf(id).sort())
  })

  it('leave nothing empty', () => {
    expect(messagesOf(messages).filter(([, text]) => !text.trim())).toEqual([])
  })
})

// A refusal of either own list is said in that list's words, built at run time from the
// reason (lib/ownLists.ts: refusalWords); the other languages follow from the check above.
it.each(['categories', 'assetKinds'])('%s have words for every refusal of an own list', (list) => {
  const keys = keysOf(id)
  expect(OWN_LIST_PROBLEMS.filter((reason) => !keys.includes(`${list}.problems.${reason}`))).toEqual([])
})

// An icon a person picks is read out by name (CategoryEditor: categories.icons.<name>).
it('have a name for every icon an own list offers', () => {
  const keys = keysOf(id)
  const icons = new Set([...Object.keys(CUSTOM_ICONS), ...Object.keys(KIND_ICONS)])
  expect([...icons].filter((icon) => !keys.includes(`categories.icons.${icon}`))).toEqual([])
})

// t('nav.home') or $t('nav.home') with a literal key; keys built at run time are skipped.
const LITERAL_KEY = /(?:\$t|\bt)\(\s*'([\w.]+)'/g
// Every page, component and module, as text (Vite's raw import).
const SOURCES: Record<string, string> = import.meta.glob('../src/**/*.{vue,ts}', {
  query: '?raw',
  import: 'default',
  eager: true,
})

function keysUsedInTheCode(): Map<string, string> {
  const used = new Map<string, string>() // key → the first file that uses it
  for (const [file, text] of Object.entries(SOURCES)) {
    for (const match of text.matchAll(LITERAL_KEY)) {
      const key = match[1]
      if (key !== undefined && !used.has(key)) used.set(key, file)
    }
  }
  return used
}

describe('the keys the code uses', () => {
  it('are found', () => {
    expect(keysUsedInTheCode().size).toBeGreaterThan(100)
  })

  it('all exist in the Indonesian messages', () => {
    const known = new Set(keysOf(id))
    const missing = [...keysUsedInTheCode()].filter(([key]) => !known.has(key))
    expect(missing).toEqual([])
  })
})
