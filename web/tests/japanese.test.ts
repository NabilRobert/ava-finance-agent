// Japanese, the third interface language (D41): its messages, its dates and numbers,
// the language switch, and the fixed line for a question in another language.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { i18n, switchLang } from '@/i18n'
import id from '@/i18n/id'
import ja from '@/i18n/ja'
import DemoChat from '@/components/signin/DemoChat.vue'
import LangSwitch from '@/layout/LangSwitch.vue'
import AccountPage from '@/pages/AccountPage.vue'
import { duration } from '@/lib/activity'
import { ApiError } from '@/lib/api'
import { monthName, rangeLabel } from '@/lib/dates'
import { failureMessage } from '@/lib/failure'
import { shortDate } from '@/lib/month'
import { savedLang } from '@/lib/preferences'
import { fileSize } from '@/lib/receipts'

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

afterEach(() => {
  switchLang('en') // the other tests read English (setup.ts)
  window.localStorage.clear()
})

describe('the Japanese messages', () => {
  it('have every key the Indonesian ones have, and nothing left empty', () => {
    expect(keysOf(ja).sort()).toEqual(keysOf(id).sort())
    expect(messagesOf(ja).filter(([, text]) => !text.trim())).toEqual([])
  })

  it('call the assistant Yosan', () => {
    switchLang('ja')
    expect(i18n.global.t('nav.about')).toBe('Yosan について')
  })
})

describe('Japanese dates and numbers', () => {
  it('names months and short dates the Japanese way', () => {
    expect(monthName('ja', '2026-12')).toBe('12月')
    expect(shortDate('2026-12-05', 'ja')).toBe('12月5日')
  })

  it('writes a range year first, with a wave dash', () => {
    expect(rangeLabel('ja', '2026-12-01', '2026-12-05')).toBe('2026年12月1日～5日')
    expect(rangeLabel('ja', '2026-10-01', '2026-12-05')).toBe('2026年10月1日～12月5日')
  })

  it('formats seconds and file sizes with Japanese numbers', () => {
    expect(duration(2400, 'ja')).toBe('2.4 秒')
    expect(fileSize(1_258_291, 'ja')).toBe('1.2 MB')
  })
})

describe('switching to Japanese', () => {
  it('shows JA beside ID and EN, and remembers it', async () => {
    const switcher = mount(LangSwitch)
    expect(switcher.findAll('button').map((button) => button.text())).toEqual(['id', 'en', 'ja'])
    await switcher.findAll('button')[2]?.trigger('click')
    expect([i18n.global.locale.value, savedLang(), document.documentElement.lang]).toEqual(['ja', 'ja', 'ja'])
  })

  it('is offered on the Account page too', async () => {
    const choices = mount(AccountPage).get('[data-test=language-row]').findAll('[role=radio]')
    expect(choices.map((choice) => choice.text())).toEqual(['Indonesia', 'English', '日本語'])
    await choices[2]?.trigger('click')
    expect(savedLang()).toBe('ja')
  })
})

describe('a question in another language', () => {
  it('gets the fixed line in the interface language', () => {
    const refusal = new ApiError(422, 'unsupported_language')
    expect(failureMessage(refusal)).toBe(
      'Yosan only answers questions in English, Indonesian or Japanese. Please ask again in one of them.',
    )
    switchLang('ja')
    expect(failureMessage(refusal)).toContain('日本語、英語、インドネシア語')
  })
})

describe('the sign-in demo in Japanese', () => {
  it('notes Japanese entries in yen, never rupiah', async () => {
    vi.useFakeTimers()
    switchLang('ja')
    const demo = mount(DemoChat)
    await vi.advanceTimersByTimeAsync(5 * 1100) // the first note and question, one line per step
    vi.useRealTimers()
    expect(demo.text()).toContain('カフェラテ · ¥480')
    expect(demo.text()).not.toContain('Rp')
  })
})
