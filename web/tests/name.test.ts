// D40: people see the name Yosan. "Ava" stays only in code names and comments, so these
// checks look at what is shown: every message in every language, and the text and labels
// written straight into components.
import { describe, expect, it } from 'vitest'
import { i18n } from '@/i18n'

const sources = import.meta.glob(['../src/**/*.vue', '../index.html'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

const SHOWN_AS_TEXT = [/>\s*Ava\s*</, /aria-label="Ava"/, /\bbot Ava\b/, /<title>Ava/]

function stringsIn(value: unknown): string[] {
  if (typeof value === 'string') return [value]
  if (value !== null && typeof value === 'object') return Object.values(value).flatMap(stringsIn)
  return []
}

describe('the name people see', () => {
  it('is never Ava in any language of the messages', () => {
    for (const [lang, messages] of Object.entries(i18n.global.messages.value)) {
      expect(
        stringsIn(messages).filter((text) => /\bAva\b/.test(text)),
        lang,
      ).toEqual([])
    }
  })

  it('is never Ava in a component or the page title', () => {
    for (const [file, source] of Object.entries(sources)) {
      for (const pattern of SHOWN_AS_TEXT) expect(source, file).not.toMatch(pattern)
    }
  })
})
