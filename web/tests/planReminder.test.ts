// The plan reminder's pop-up (D137, D138): each of the three reminders in its own words, with
// the dates and, once on Gratis, Gratis's limits from Ava's catalogue; a way to Paket and a way
// to close it, and either way Ava hears it was seen, so it doesn't come back.
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import PlanReminderDialog from '@/components/plan/PlanReminderDialog.vue'
import * as api from '@/lib/api'
import type { PlanReminder } from '@/lib/plan'
import { closePlanReminder, loadPlanReminder, planReminder } from '@/lib/planReminder'
import { i18n } from '@/i18n'
import { dayWithYear } from '@/lib/month'
import { planToday, summaryWith } from './planFixtures'

const ENDS = { ends_on: '2027-01-31', gratis_on: '2027-02-04' }
const GRATIS = summaryWith(planToday('gratis', null)).plans.find((offer) => offer.name === 'gratis')?.limits ?? null

function dialogWith(reminder: PlanReminder, gratisLimits = GRATIS) {
  return mount(PlanReminderDialog, {
    props: { reminder, gratisLimits },
    global: { stubs: { teleport: true, RouterLink: RouterLinkStub } },
  })
}

afterEach(() => {
  i18n.global.locale.value = 'en'
  vi.restoreAllMocks()
  planReminder.shown = null
  planReminder.gratis = null
})

describe('the reminder’s words', () => {
  it('says when Pribadi ends, three days before', () => {
    const dialog = dialogWith({ kind: 'ends_soon', ...ENDS })
    expect(dialog.text()).toContain('Your Pribadi ends soon')
    expect(dialog.get('[data-test=plan-reminder-note]').text()).toBe(
      'Pribadi runs until 31 Jan 2027. Renew it on the Plan page to keep it going.',
    )
  })

  it.each(['id', 'en', 'ja'] as const)(
    'names the last day by its date in %s, never as today, as it may be read days later',
    async (lang) => {
      i18n.global.locale.value = lang
      const dialog = dialogWith({ kind: 'last_day', ...ENDS })
      const title = dialog.get('[data-test=plan-reminder-title]').text()
      const said = `${title} ${dialog.get('[data-test=plan-reminder-note]').text()}`
      expect(title).toContain(dayWithYear(ENDS.ends_on, lang))
      expect(said.toLowerCase()).not.toMatch(/hari ini|today|今日/)
    },
  )

  it('says on the last day when Gratis begins', () => {
    const dialog = dialogWith({ kind: 'last_day', ...ENDS })
    expect(dialog.get('[data-test=plan-reminder-note]').text()).toContain('becomes Gratis on 4 Feb 2027')
  })

  it('names Gratis’s limits from Ava’s catalogue once on Gratis', () => {
    const dialog = dialogWith({ kind: 'on_gratis', ...ENDS })
    const limits = GRATIS ?? { ai_questions_per_day: -1, receipts_per_month: -1 }
    expect(dialog.get('[data-test=plan-reminder-note]').text()).toBe(
      `Gratis gives ${limits.ai_questions_per_day} AI questions a day and ${limits.receipts_per_month} receipt photos a month. All your entries are kept.`,
    )
  })

  it('leads to the Paket page and closes either way', async () => {
    const dialog = dialogWith({ kind: 'ends_soon', ...ENDS })
    expect(dialog.getComponent(RouterLinkStub).props('to')).toBe('/plan')
    await dialog.get('[data-test=plan-reminder-open]').trigger('click')
    await dialog.get('[data-test=plan-reminder-close]').trigger('click')
    expect(dialog.emitted('close')).toHaveLength(2)
  })
})

describe('showing and closing it', () => {
  it('takes the reminder and Gratis’s limits from the plan', async () => {
    const reminder: PlanReminder = { kind: 'last_day', ...ENDS }
    vi.spyOn(api, 'getJson').mockResolvedValue({ ...summaryWith(planToday('paid', '2027-01-31')), reminder })
    await loadPlanReminder()
    expect(planReminder.shown).toEqual(reminder)
    expect(planReminder.gratis).toEqual(GRATIS)
  })

  it('tells Ava which one was seen, and hides it at once', async () => {
    planReminder.shown = { kind: 'ends_soon', ...ENDS }
    const seen = vi.spyOn(api, 'postJson').mockResolvedValue({ status: 'seen' })
    await closePlanReminder()
    expect(seen).toHaveBeenCalledWith('/api/plan/reminder-seen', { kind: 'ends_soon', ends_on: '2027-01-31' })
    expect(planReminder.shown).toBeNull()
  })

  it('stays closed on the page when Ava can’t be told, to come back next visit', async () => {
    planReminder.shown = { kind: 'ends_soon', ...ENDS }
    vi.spyOn(api, 'postJson').mockRejectedValue(new Error('offline'))
    await closePlanReminder()
    await flushPromises()
    expect(planReminder.shown).toBeNull()
  })
})
