// The interface language (Indonesian first, then English and Japanese, D41): vue-i18n
// with one message file per language. Entries themselves are written freely, in any language.
// Indonesian is built in (it is also the fallback); English and Japanese load when first
// used, so a browser downloads only the language it shows. main.ts loads the saved one
// before the app appears.
import { createI18n } from 'vue-i18n'
import { saveLang, savedLang, type Lang } from '@/lib/preferences'
import id from './id'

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
  locale: 'id',
  fallbackLocale: 'id',
  messages: { id } as Record<Lang, MessageSchema>,
})

const LOADERS: Record<Exclude<Lang, 'id'>, () => Promise<{ default: MessageSchema }>> = {
  en: () => import('./en'),
  ja: () => import('./ja'),
}
const loaded = new Set<Lang>(['id'])

// Fetches a language's messages once; Indonesian is always there.
export async function loadLanguage(lang: Lang): Promise<void> {
  if (loaded.has(lang) || lang === 'id') return
  i18n.global.setLocaleMessage(lang, (await LOADERS[lang]()).default)
  loaded.add(lang)
}

// Switch the interface language and remember it in this browser. A language not loaded yet
// shows once its messages arrive; until then the page stays in the one it was in.
export function switchLang(lang: Lang): void {
  saveLang(lang)
  if (loaded.has(lang)) {
    i18n.global.locale.value = lang
    return
  }
  void loadLanguage(lang).then(() => (i18n.global.locale.value = lang))
}

// The saved language, loaded and shown: before the app appears (main.ts).
export async function showSavedLanguage(): Promise<void> {
  const lang = savedLang()
  await loadLanguage(lang)
  i18n.global.locale.value = lang
}
