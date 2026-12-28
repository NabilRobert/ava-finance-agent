// How the admin's pages name a person (D48, D144): the web's half of Ava's one rule
// (src/ava/people/shown_names.py), used by Pembayaran and the admin's bell. Ava has already
// hidden what the person's agreement doesn't show, so this only puts the names in order,
// labelled so the two usernames are never confused: "Yosan: citra2 · Telegram: Citra
// @citra_tg · #a1b2c3".

// The products' own names, the same in every language, as Ava labels them.
const YOSAN_LABEL = 'Yosan'
const TELEGRAM_LABEL = 'Telegram'
const SEPARATOR = ' · '

export interface ShownName {
  tag: string // the short tag Proses Yosan shows, always
  yosan_username: string | null // null before they accepted v11, or not chosen yet
  display_name: string | null // Telegram's name; null when their agreement hides it, or none
  telegram_username: string | null // null when hidden, or their Telegram has no @name
}

export function shownNameLine(shown: ShownName): string {
  const parts: string[] = []
  if (shown.yosan_username) parts.push(`${YOSAN_LABEL}: ${shown.yosan_username}`)
  const telegram = [shown.display_name, shown.telegram_username ? `@${shown.telegram_username}` : null]
  const telegramNames = telegram.filter((name): name is string => name !== null && name !== '')
  if (telegramNames.length > 0) parts.push(`${TELEGRAM_LABEL}: ${telegramNames.join(' ')}`)
  parts.push(`#${shown.tag}`)
  // A Telegram name can hold a line break: collapsed, as Ava does, so it never adds a line.
  return parts.join(SEPARATOR).split(/\s+/).join(' ')
}
