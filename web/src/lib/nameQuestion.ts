// D112: a message that is only an amount ("25rb") makes no draft yet. Yosan asks what it
// was for, with an example built from the amount as typed, the line Telegram and WhatsApp
// send too (bot/replies.py: name_question). The next message names it, or "batal" ends
// the wait; Ava keeps the waiting amount (ava/entries/name_wait.py), so this is words only.
import type { NoteKind } from '@/components/ui/NoteBox.vue'
import { i18n } from '@/i18n'

export interface NameWaitNote {
  kind: NoteKind
  text: string
}

export function nameWaitNote(status: string, typed: string): NameWaitNote | null {
  const t = i18n.global.t
  if (status === 'name_cancelled') return { kind: 'info', text: t('add.nameCancelled') }
  if (status !== 'needs_name') return null
  const amount = typed.trim().split(/\s+/).join(' ')
  const name = t('add.exampleName')
  return { kind: 'question', text: t('add.needsName', { amount, name, example: `${name} ${amount}` }) }
}
