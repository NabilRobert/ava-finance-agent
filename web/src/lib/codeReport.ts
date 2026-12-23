// "Report it" in the sign-in code email (D97): the link opens /report#<token>. The token
// sits after the #, so the browser never sends it to a server, and this page posts it.
// Every token gets the same answer, used, expired or made up, so the page always thanks.
import { postFromPage } from './api'

export const REPORT_PATH = '/report'

// The token from the address's #, or '' when there is none: the server answers '' like
// any token that does nothing, so the page needs no case of its own for it.
export function reportTokenFrom(hash: string): string {
  return hash.startsWith('#') ? hash.slice(1) : ''
}

export async function reportCode(token: string): Promise<void> {
  await postFromPage('/api/code-reports', { token })
}
