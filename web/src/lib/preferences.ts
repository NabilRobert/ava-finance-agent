// Per-browser choices: the interface language, light, dark or the device's look, and the
// theme (the classic ledger, MOT or DUN).
// Kept in localStorage, which can be missing or blocked; then the defaults apply.

export type Lang = 'id' | 'en' | 'ja'
export const LANGS: readonly Lang[] = ['id', 'en', 'ja']
// The Intl locale each interface language formats dates and numbers with.
export const LOCALES: Record<Lang, string> = { id: 'id-ID', en: 'en-GB', ja: 'ja-JP' }
export type Theme = 'device' | 'light' | 'dark'
export type Style = 'ledger' | 'mot' | 'dun'
// The themes in the order the Account page offers them; the first is the default.
export const STYLES: readonly Style[] = ['ledger', 'mot', 'dun']

const LANG_KEY = 'ava-lang'
const THEME_KEY = 'ava-theme'
const STYLE_KEY = 'ava-style'
const SEEN_RELEASE_KEY = 'ava-seen-release' // the newest "what's new" this browser has shown
// Each theme has its own logo, so the tab's icon follows the theme too.
const FAVICONS: Record<Style, string> = {
  ledger: '/favicon.svg',
  mot: '/favicon-mot.svg',
  dun: '/favicon-dun.svg',
}

function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function write(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // A private window or blocked storage: the choice lasts until the page closes.
  }
}

function isLang(value: string | null): value is Lang {
  return LANGS.some((lang) => lang === value)
}

// Whether this browser has a language of its own, which wins over one chosen elsewhere.
export function hasSavedLang(): boolean {
  return isLang(read(LANG_KEY))
}

export function savedLang(): Lang {
  const saved = read(LANG_KEY)
  return isLang(saved) ? saved : 'id'
}

export function saveLang(lang: Lang): void {
  write(LANG_KEY, lang)
  document.documentElement.lang = lang
}

export function savedTheme(): Theme {
  const theme = read(THEME_KEY)
  return theme === 'light' || theme === 'dark' ? theme : 'device'
}

// "device" removes the attribute, so the stylesheet follows prefers-color-scheme.
export function applyTheme(theme: Theme): void {
  write(THEME_KEY, theme)
  if (theme === 'device') document.documentElement.removeAttribute('data-theme')
  else document.documentElement.setAttribute('data-theme', theme)
}

export function savedStyle(): Style {
  const saved = read(STYLE_KEY)
  return STYLES.find((style) => style === saved) ?? 'ledger'
}

// "ledger" removes the attribute, so style.css's own tokens apply; any other lets its
// theme-<name>.css win.
export function applyStyle(style: Style): void {
  write(STYLE_KEY, style)
  if (style === 'ledger') document.documentElement.removeAttribute('data-style')
  else document.documentElement.setAttribute('data-style', style)
  document.querySelector<HTMLLinkElement>('link[rel="icon"]')?.setAttribute('href', FAVICONS[style])
}

// The newest release whose "what's new" this browser has shown, or null for none yet.
export function seenRelease(): string | null {
  return read(SEEN_RELEASE_KEY)
}

export function saveSeenRelease(releaseId: string): void {
  write(SEEN_RELEASE_KEY, releaseId)
}
