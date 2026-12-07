// The interface language (Indonesian first, then English and Japanese, D41): vue-i18n
// with one message file per language. Entries themselves are written freely, in any language.
import { createI18n } from 'vue-i18n'
import { saveLang, savedLang, type Lang } from '@/lib/preferences'
import en from './en'
import id from './id'
import ja from './ja'

// The locale is a Lang everywhere (useI18n().locale too), not any string. vue-i18n's t()
// still takes any string key, so tests/i18n_keys.test.ts checks every key the code uses.
type MessageSchema = typeof id

declare module '@intlify/core-base' {
  interface GeneratedTypeConfig {
    locale: Lang
  }
}

export const i18n = createI18n<[MessageSchema], Lang, false>({
  legacy: false,
  locale: savedLang(),
  fallbackLocale: 'id',
  messages: { id, en, ja },
})

// Switch the interface language and remember it in this browser.
export function switchLang(lang: Lang): void {
  i18n.global.locale.value = lang
  saveLang(lang)
}
