// The token in a sign-in link from the bot (D30): `…/#signin=<token>`. It sits after `#`,
// which browsers never send to a server, so it can't land in a log or a link preview.
const SIGNIN_PREFIX = '#signin='
const TOKEN_PATTERN = /^[A-Za-z0-9_-]{16,64}$/

export function signinTokenFrom(hash: string): string | null {
  if (!hash.startsWith(SIGNIN_PREFIX)) return null
  const token = hash.slice(SIGNIN_PREFIX.length)
  return TOKEN_PATTERN.test(token) ? token : null
}
