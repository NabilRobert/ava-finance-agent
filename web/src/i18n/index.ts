// The interface language (Indonesian first, English as the switch): vue-i18n with one
// message file per language. Entries themselves are written freely, in any language.
import { createI18n } from 'vue-i18n'
import { saveLang, savedLang, type Lang } from '@/lib/preferences'
import en from './en'
import id from './id'

export const i18n = createI18n({
  legacy: false,
  locale: savedLang(),
  fallbackLocale: 'id',
  messages: { id, en },
})

// Switch the interface language and remember it in this browser.
export function switchLang(lang: Lang): void {
  i18n.global.locale.value = lang
  saveLang(lang)
}
