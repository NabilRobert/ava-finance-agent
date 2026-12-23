// "Report it" in the sign-in code email (D97): the link opens /report#<token>. The token
// sits after the #, so the browser never sends it to a server; this page posts it with the
// owner's description of what happened. Only an inbox on a Yosan account gets a link, so
// the report is theirs: it answers with its reference ("3F2A6C"), which the owner and the
// admin both use to name it. A used, expired or made-up link answers that it's gone, and
// while reports are off (REPORTS_ON) the route doesn't exist.
import { ApiError, postFromPage } from './api'

export const REPORT_PATH = '/report'
const NOT_FOUND = 404 // reports are off
const GONE = 410 // the link was used, has expired, or was never made

export type CodeReportOutcome = { kind: 'reported'; reference: string } | { kind: 'gone' } | { kind: 'off' }

// The token from the address's #, or '' when there is none: the server answers '' like
// any link that is gone, so the page needs no case of its own for it.
export function reportTokenFrom(hash: string): string {
  return hash.startsWith('#') ? hash.slice(1) : ''
}

// Sends the report; any other failure (a refused card number, Yosan out of reach) throws.
export async function reportCode(token: string, text: string): Promise<CodeReportOutcome> {
  try {
    const filed = await postFromPage<{ reference: string }>('/api/code-reports', { token, text })
    return { kind: 'reported', reference: filed.reference }
  } catch (error) {
    if (error instanceof ApiError && error.status === NOT_FOUND) return { kind: 'off' }
    if (error instanceof ApiError && error.status === GONE) return { kind: 'gone' }
    throw error
  }
}
