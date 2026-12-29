// Per-browser choices: the interface language, light, dark or the device's look, the theme
// (MOT, DUN, DDO or FF4), and whether the overview shows its charts.
// Kept in localStorage, which can be missing or blocked; then the defaults apply.

export type Lang = 'id' | 'en' | 'ja'
export const LANGS: readonly Lang[] = ['id', 'en', 'ja']
// Offered whatever AVA_JAPANESE_ON says, as Ava's BASE_LANGUAGES (D154): the pickers show
// these until /api/me names Ava's list, and keep them when it can't be reached.
export const ALWAYS_OFFERED: readonly Lang[] = ['id', 'en']
// The Intl locale each interface language formats dates and numbers with.
export const LOCALES: Record<Lang, string> = { id: 'id-ID', en: 'en-GB', ja: 'ja-JP' }
// Each language by its own name, the same whichever language the page is in.
export const LANG_NAMES: Record<Lang, string> = { id: 'Indonesia', en: 'English', ja: '日本語' }
export type Theme = 'device' | 'light' | 'dark'
export type Style = 'mot' | 'dun' | 'ddo' | 'ff4'
// The themes in the order the Account page offers them.
export const STYLES: readonly Style[] = ['mot', 'dun', 'ddo', 'ff4']
// What a browser shows until someone picks a theme on Account.
export const DEFAULT_STYLE: Style = 'ff4'

const LANG_KEY = 'ava-lang'
const THEME_KEY = 'ava-theme'
// Until FF4 became the default, opening the app saved the theme it showed under 'ava-style',
// so every browser had MOT saved whether or not anyone picked it. Picks now live under a new
// key: everyone starts on FF4 once, and only a pick made since is kept.
const STYLE_KEY = 'ava-style-picked'
const SEEN_RELEASE_KEY = 'ava-seen-release' // the newest "what's new" this browser has shown
const CHARTS_HIDDEN_KEY = 'ava-charts-hidden' // '1' when the overview's charts are hidden
const EMAIL_CARD_KEY = 'ava-email-card-later' // '1' once Home's add-email card got "Later"
// Each theme has its own logo, so the tab's icon follows the theme too.
const FAVICONS: Record<Style, string> = {
  mot: '/favicon-mot.svg',
  dun: '/favicon-dun.svg',
  ddo: '/favicon-ddo.svg',
  ff4: '/favicon-ff4.svg',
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
  // The classic ledger is gone: a browser that had it, or anything unknown, gets the default.
  return STYLES.find((style) => style === saved) ?? DEFAULT_STYLE
}

// A theme picked on Account: remembered, then shown.
export function applyStyle(style: Style): void {
  write(STYLE_KEY, style)
  showStyle(style)
}

// Shows a theme without remembering it, as the app does when it opens: only a pick is saved,
// so a browser nobody picked for follows DEFAULT_STYLE when it changes. Each theme's
// theme-<name>.css sets its token values under this attribute.
export function showStyle(style: Style): void {
  document.documentElement.setAttribute('data-style', style)
  document.querySelector<HTMLLinkElement>('link[rel="icon"]')?.setAttribute('href', FAVICONS[style])
}

// The newest release whose "what's new" this browser has shown, or null for none yet.
export function seenRelease(): string | null {
  return read(SEEN_RELEASE_KEY)
}

export function saveSeenRelease(releaseId: string): void {
  write(SEEN_RELEASE_KEY, releaseId)
}

// Whether this browser hides the overview's charts; shown until someone hides them.
export function savedChartsHidden(): boolean {
  return read(CHARTS_HIDDEN_KEY) === '1'
}

export function saveChartsHidden(isHidden: boolean): void {
  write(CHARTS_HIDDEN_KEY, isHidden ? '1' : '0')
}

// Whether this browser put off Home's add-email card (D82). Account still offers it.
export function isEmailCardPutOff(): boolean {
  return read(EMAIL_CARD_KEY) === '1'
}

export function putOffEmailCard(): void {
  write(EMAIL_CARD_KEY, '1')
}
