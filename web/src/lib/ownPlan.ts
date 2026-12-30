// The signed-in person's plan as every page needs it (D138, D160): the shell's banner and the
// closed pages while the account is frozen for not paying, and the newest reminder's pop-up.
// AppShell loads it once; Paket hands over what it reads, so an approved payment takes the
// banner away; a refusal in a tab opened before the freeze loads it again. This freeze is not
// the one a person asks for (D102, session.me.is_frozen): paying opens it.
import { reactive } from 'vue'
import { i18n } from '@/i18n'
import { getJson, postJson } from './api'
import { dayWithYear } from './month'
import { planStanding, type PlanReminder, type PlanSummary } from './plan'
import type { Lang } from './preferences'
import { forgetOnSignOut } from './session'

const UNPAID = 'unpaid' // Ava's refusal (src/ava/metadata/vocabulary.py)

interface OwnPlan {
  today: PlanSummary | null // null until read, and while plans are off
  reminder: PlanReminder | null // the pop-up on screen; null: none
}

export const ownPlan = reactive<OwnPlan>({ today: null, reminder: null })
forgetOnSignOut(() => Object.assign(ownPlan, { today: null, reminder: null }))

export interface UnpaidDays {
  frozenOn: string
  deletedOn: string | null // null: no day can be named now
}

// Since when the account is frozen for not paying, and when it is deleted; null: it isn't frozen,
// also while a proof is checked, though the days still come (they count if it's turned down).
export function unpaidDays(plan: PlanSummary | null): UnpaidDays | null {
  if (!plan || planStanding(plan) !== 'unpaid' || !plan.frozen_on) return null
  return { frozenOn: plan.frozen_on, deletedOn: plan.deleted_on }
}

// What plan.standingNote.unpaid says of the days, in the page's language.
export function unpaidWords(days: UnpaidDays, lang: Lang): { frozen: string; onDeletionDay: string } {
  const { frozenOn, deletedOn } = days
  const onDeletionDay = deletedOn ? i18n.global.t('plan.onDeletionDay', { day: dayWithYear(deletedOn, lang) }) : ''
  return { frozen: dayWithYear(frozenOn, lang), onDeletionDay }
}

export async function loadOwnPlan(): Promise<void> {
  ownPlan.today = await getJson<PlanSummary>('/api/plan')
}

// The pop-up shows on whichever page the person opens first, once a visit.
export async function loadPlanAndReminder(): Promise<void> {
  await loadOwnPlan()
  ownPlan.reminder = ownPlan.today?.reminder ?? null
}

// Closed at once on the page; if Ava doesn't hear it, the pop-up comes back next visit.
export async function closePlanReminder(): Promise<void> {
  const shown = ownPlan.reminder
  if (!shown) return
  ownPlan.reminder = null
  await postJson('/api/plan/reminder-seen', { kind: shown.kind, ends_on: shown.ends_on }).catch(() => undefined)
}

// A refusal for not paying in a tab from before the freeze, or before a proof was turned down: the banner shows from here on. If
// the read fails, the refusal was still told in words.
export function catchUpOnUnpaid(reason: string): void {
  if (reason !== UNPAID || unpaidDays(ownPlan.today)) return
  loadOwnPlan().catch(() => undefined)
}
