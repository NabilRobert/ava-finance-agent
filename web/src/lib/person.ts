// The signed-in person as the web shows them (D36): the name and @username Telegram last
// gave Ava, a first name for the greeting, and initials for the avatar.

const INITIALS_FROM = 2 // "Rina Wulandari" → "RW"

export function firstName(name: string | null | undefined): string | null {
  const first = (name ?? '').trim().split(/\s+/)[0]
  return first ? first : null
}

export function initials(name: string | null | undefined): string {
  const words = (name ?? '').trim().split(/\s+/).filter(Boolean)
  const letters = words.slice(0, INITIALS_FROM).map((word) => word[0]?.toUpperCase() ?? '')
  return letters.join('') || '?'
}

export function handle(username: string | null | undefined): string | null {
  return username ? `@${username}` : null
}

// "Rina Wulandari (@rinawu)", or whichever of the two there is; null with neither.
export function nameWithHandle(name: string | null | undefined, username: string | null | undefined): string | null {
  const at = handle(username)
  if (name && at) return `${name} (${at})`
  return name || at
}
