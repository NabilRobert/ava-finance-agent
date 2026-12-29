// The interface language (Indonesian first, then English and Japanese, D41): vue-i18n
// with one message file per language. Entries themselves are written freely, in any language.
// Indonesian is built in (it is also the fallback); English and Japanese load when first
// used, so a browser downloads only the language it shows. main.ts loads the saved one
// before the app appears. Japanese is switched off, not deleted (D154): its messages stay,
// and the pickers offer only the languages /api/me names, from Ava's one list.
import { ref } from 'vue'
import { createI18n } from 'vue-i18n'
import { ALWAYS_OFFERED, LANGS, saveLang, savedLang, type Lang } from '@/lib/preferences'
import id from './id'

// The locale is a Lang everywhere (useI18n().locale too), not any string. vue-i18n's t()
// still takes any string key, so tests/messages.test.ts checks every key the code uses.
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

// Switch the interface language and remember it in this browser.
export function switchLang(lang: Lang): void {
  saveLang(lang)
  showLang(lang)
}

// Show a language without saving it. One not loaded yet shows once its messages arrive;
// until then the page stays in the one it was in.
function showLang(lang: Lang): void {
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

// The languages Ava offers, as /api/me says (D154). Indonesian and English until it answers,
// and when it can't be reached, so a picker is never empty; Japanese only once Ava names it.
export const offeredLangs = ref<readonly Lang[]>(ALWAYS_OFFERED)

// Takes /api/me's list, in the page's own order (Indonesian first). A page showing a language no longer offered (a browser that saved
// Japanese) shows the fallback instead; the saved choice stays, for when it comes back.
export function takeOfferedLangs(langs: readonly Lang[], fallback: Lang): void {
  offeredLangs.value = LANGS.filter((lang) => langs.includes(lang))
  if (!langs.includes(i18n.global.locale.value)) showLang(fallback)
}
