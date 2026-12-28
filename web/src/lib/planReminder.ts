// The plan reminder's pop-up (D137, D138): Ava's GET /api/plan carries the newest reminder not
// closed on the web yet, and closing it tells Ava, so it doesn't come back on any device. The
// pop-up shows on whichever page the person opens first; Gratis's limits come with it, so the
// words after the grace name them from Ava's own catalogue.
import { reactive } from 'vue'
import { getJson, postJson } from './api'
import type { PlanLimits, PlanReminder, PlanSummary } from './plan'

export const planReminder = reactive<{ shown: PlanReminder | null; gratis: PlanLimits | null }>({
  shown: null,
  gratis: null,
})

export async function loadPlanReminder(): Promise<void> {
  const summary = await getJson<PlanSummary>('/api/plan')
  planReminder.shown = summary.reminder
  planReminder.gratis = summary.plans.find((offer) => offer.name === 'gratis')?.limits ?? null
}

// Closed at once on the page; if Ava doesn't hear it, the pop-up comes back next visit.
export async function closePlanReminder(): Promise<void> {
  const shown = planReminder.shown
  if (!shown) return
  planReminder.shown = null
  await postJson('/api/plan/reminder-seen', { kind: shown.kind, ends_on: shown.ends_on }).catch(() => undefined)
}
