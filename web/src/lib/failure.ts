// What to tell the person when a call fails, in the interface language: Ava's reason
// for refusing, or that Ava can't be reached right now.
import { i18n } from '@/i18n'
import { ApiError } from './api'

export function failureMessage(error: unknown, refusedKey = 'common.refused'): string {
  const { t } = i18n.global
  return error instanceof ApiError ? t(refusedKey, { reason: error.reason }) : t('common.unreachable')
}
