// Japanese switched off, not deleted (D154): the page offers only the languages /api/me
// names from Ava's list (Indonesian and English when it can't be reached), a browser that saved Japanese shows English and keeps its
// choice, and Japanese is offered again once Ava's list has it.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { i18n, offeredLangs, switchLang } from '@/i18n'
import LangSwitch from '@/layout/LangSwitch.vue'
import * as api from '@/lib/api'
import { savedLang, type Lang } from '@/lib/preferences'
import { loadMe } from '@/lib/session'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

// What the page offers before /api/me has answered, kept to put back after each test.
const OFFERED_BEFORE_AVA_ANSWERS = offeredLangs.value

function avaOffers(languages: Lang[]): void {
  vi.mocked(api.getJson).mockResolvedValue({
    signed_in: false,
    bot_username: null,
    bot_id: null,
    languages,
    fallback_language: 'en',
  })
}

afterEach(() => {
  offeredLangs.value = OFFERED_BEFORE_AVA_ANSWERS
  switchLang('en') // the other tests read English (setup.ts)
  window.localStorage.clear()
})

describe('the languages the page offers', () => {
  it('are the ones /api/me names: no Japanese while Ava offers only id and en', async () => {
    avaOffers(['id', 'en'])
    await loadMe()
    expect(
      mount(LangSwitch)
        .findAll('button')
        .map((button) => button.text()),
    ).toEqual(['id', 'en'])
  })

  it('show English to a browser that saved Japanese, and keep what it saved', async () => {
    switchLang('ja')
    avaOffers(['id', 'en'])
    await loadMe()
    expect([i18n.global.locale.value, savedLang()]).toEqual(['en', 'ja'])
  })

  it('are Indonesian and English when /api/me fails, never an empty choice', async () => {
    vi.mocked(api.getJson).mockRejectedValue(new Error('Ava is down'))
    await expect(loadMe()).rejects.toThrow()
    expect(
      mount(LangSwitch)
        .findAll('button')
        .map((button) => button.text()),
    ).toEqual(['id', 'en'])
  })

  it('offer Japanese again once Ava does', async () => {
    avaOffers(['id', 'en', 'ja'])
    await loadMe()
    const buttons = mount(LangSwitch).findAll('button')
    expect(buttons.map((button) => button.text())).toEqual(['id', 'en', 'ja'])
  })
})
