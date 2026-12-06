// What to say when a draft's button finds it gone (D37): it was saved or turned down
// already, perhaps on Telegram or in another tab, or it's simply gone. Ava's answer for
// a gone draft carries what her Ask thread knows of it.
import { i18n } from '@/i18n'
import { ApiError } from './api'
import { formatMoney } from './money'

interface GoneDraft {
  status?: string
  outcome?: 'saved' | 'discarded'
  entry?: { transaction_name: string; amount_minor: number; currency?: string }
}

// The draft's fate if this error says it's gone (a 404), else null.
export function goneDraftOf(error: unknown): GoneDraft | null {
  if (!(error instanceof ApiError) || error.status !== 404) return null
  return error.body as GoneDraft
}

export function goneDraftText(gone: GoneDraft): string {
  const { t } = i18n.global
  const entry = gone.entry
  if (gone.outcome === 'saved' && entry) {
    return t('draft.alreadySavedAs', {
      name: entry.transaction_name,
      amount: formatMoney(entry.amount_minor, entry.currency),
    })
  }
  if (gone.outcome === 'saved') return t('draft.alreadySaved')
  if (gone.outcome === 'discarded') return t('draft.alreadyDiscarded')
  return t('draft.gone')
}
