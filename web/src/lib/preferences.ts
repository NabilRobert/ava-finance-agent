// Per-browser choices: the interface language and light, dark or the device's look.
// Kept in localStorage, which can be missing or blocked; then the defaults apply.

export type Lang = 'id' | 'en'
export type Theme = 'device' | 'light' | 'dark'

const LANG_KEY = 'ava-lang'
const THEME_KEY = 'ava-theme'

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

export function savedLang(): Lang {
  return read(LANG_KEY) === 'en' ? 'en' : 'id'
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
