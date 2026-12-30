// What to tell the person when a call fails, in the interface language: Ava's reason
// for refusing, or that Ava can't be reached right now. A question in a language Yosan
// doesn't answer in gets a fixed line in the interface language (D41).
import { i18n } from '@/i18n'
import { ApiError } from './api'
import { fullDate } from './dates'
import { catchUpOnUnpaid } from './ownPlan'
import { catchUpOnFreeze } from './session'

// A card or account number refused (bug 124). Ava's entry and draft changes say so as
// {"status": "sensitive_number"}, which reaches ApiError as its body, not its reason.
export function isSensitiveRefusal(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false
  return error.reason === 'sensitive_number' || error.body.status === 'sensitive_number'
}

export function failureMessage(error: unknown, refusedKey = 'common.refused'): string {
  const { t } = i18n.global
  if (!(error instanceof ApiError)) return t('common.unreachable')
  if (error.reason === 'rate_limited') return t('common.slowDown') // the person's limit (D38)
  if (error.reason === 'unsupported_language') return t('ask.otherLanguage') // D41
  if (error.reason === 'assets_off') return t('common.assetsOff') // what to do, not the code
  if (isSensitiveRefusal(error)) return t('add.sensitive')
  if (error.reason === 'frozen') {
    catchUpOnFreeze(error.reason) // a tab from before the Freeze catches up (bug 106)
    return t('shell.frozen') // paused at their request (D102)
  }
  if (error.reason === 'unpaid') {
    catchUpOnUnpaid(error.reason) // likewise for a freeze for not paying (D160)
    return t('plan.unpaid.refused')
  }
  return t(refusedKey, { reason: error.reason })
}

// Attaching to a saved entry (D68): rate_limited there is the day's receipt quota, not a
// burst, and overloaded is the server's disk, not the file.
const RECEIPT_REFUSALS: Record<string, string> = {
  rate_limited: 'receipt.quotaReached',
  overloaded: 'receipt.storageFull',
}

// The plan's receipts for the month are used (D129): when they come back, in words.
function monthUsedMessage(error: unknown): string | null {
  if (!(error instanceof ApiError) || error.reason !== 'receipt_limit') return null
  const backOn = error.body.back_on
  if (typeof backOn !== 'string') return null
  const lang = i18n.global.locale.value
  return i18n.global.t('receipt.monthUsed', { day: fullDate(lang, backOn) })
}

export function receiptFailureMessage(error: unknown): string {
  const monthUsed = monthUsedMessage(error)
  if (monthUsed) return monthUsed
  const key = error instanceof ApiError ? RECEIPT_REFUSALS[error.reason] : undefined
  return key ? i18n.global.t(key) : failureMessage(error, 'attach.refusedNote')
}

// After an entry is saved (Ask, the Add page), its receipts were refused: the entry stands.
// The day's quota and a full disk are told as what they are (bugs 56b, 57b); anything else
// is the file itself, too large or of the wrong type.
export function savedReceiptMessage(error: unknown): string {
  const { t } = i18n.global
  const monthUsed = monthUsedMessage(error)
  if (monthUsed) return t('add.savedThen', { why: monthUsed })
  const key = error instanceof ApiError ? RECEIPT_REFUSALS[error.reason] : undefined
  return key ? t('add.savedThen', { why: t(key) }) : t('add.receiptRefused')
}
