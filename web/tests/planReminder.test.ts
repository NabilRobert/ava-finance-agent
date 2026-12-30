// The plan reminder's pop-up (D138, D160): each kind in its own words, naming the freeze and
// the deletion by their dates; a way to Paket, the person's data near the freeze and the
// deletion, and a way to close it. Either way Ava hears it was seen, so it doesn't come back.
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import PlanReminderDialog from '@/components/plan/PlanReminderDialog.vue'
import * as api from '@/lib/api'
import { closePlanReminder, loadPlanAndReminder, ownPlan } from '@/lib/ownPlan'
import type { PlanReminder, ReminderKind } from '@/lib/plan'
import { i18n } from '@/i18n'
import { dayWithYear } from '@/lib/month'
import { planToday, summaryWith } from './planFixtures'

const DAYS = { ends_on: '2027-01-31', frozen_on: '2027-02-04', deleted_on: '2027-03-06' }
const WARNINGS: ReminderKind[] = ['ends_soon', 'last_day', 'extra_day', 'last_extra_day', 'before_deletion']
const GOOD_NEWS: ReminderKind[] = ['plan_started', 'active_again']

function dialogWith(kind: ReminderKind) {
  return mount(PlanReminderDialog, {
    props: { reminder: { kind, ...DAYS } },
    global: { stubs: { teleport: true, RouterLink: RouterLinkStub } },
  })
}

function saidBy(dialog: ReturnType<typeof dialogWith>): string {
  return `${dialog.get('[data-test=plan-reminder-title]').text()} ${dialog.get('[data-test=plan-reminder-note]').text()}`
}

afterEach(() => {
  i18n.global.locale.value = 'en'
  vi.restoreAllMocks()
  Object.assign(ownPlan, { today: null, reminder: null })
})

describe('the reminder’s words', () => {
  it.each(WARNINGS)('name the freeze and the deletion by their dates (%s)', (kind) => {
    for (const lang of ['id', 'en'] as const) {
      i18n.global.locale.value = lang
      const said = saidBy(dialogWith(kind))
      expect(said).toContain(dayWithYear(DAYS.frozen_on, lang))
      expect(said).toContain(dayWithYear(DAYS.deleted_on, lang))
    }
  })

  it.each(GOOD_NEWS)('say until which day they can record, and nothing of a freeze (%s)', (kind) => {
    const said = saidBy(dialogWith(kind))
    expect(said).toContain('runs until 31 Jan 2027')
    expect(said).not.toContain('2027-02-04')
    expect(said).not.toContain('deleted')
  })

  it.each([...WARNINGS, ...GOOD_NEWS])('never say today, as it may be read days later (%s)', (kind) => {
    for (const lang of ['id', 'en'] as const) {
      i18n.global.locale.value = lang
      expect(saidBy(dialogWith(kind)).toLowerCase()).not.toMatch(/hari ini|besok|today|tomorrow/)
    }
  })

  it('leads to the Paket page and closes either way', async () => {
    const dialog = dialogWith('ends_soon')
    expect(dialog.getComponent(RouterLinkStub).props('to')).toBe('/plan')
    await dialog.get('[data-test=plan-reminder-open]').trigger('click')
    await dialog.get('[data-test=plan-reminder-close]').trigger('click')
    expect(dialog.emitted('close')).toHaveLength(2)
  })

  it('offers the person’s data only near the freeze and the deletion', () => {
    const offering = [...WARNINGS, ...GOOD_NEWS].filter((kind) =>
      dialogWith(kind).find('[data-test=download-data]').exists(),
    )
    expect(offering).toEqual(['last_extra_day', 'before_deletion'])
  })
})

describe('showing and closing it', () => {
  const REMINDER: PlanReminder = { kind: 'ends_soon', ...DAYS }

  it('takes the reminder from the plan', async () => {
    const plan = { ...summaryWith(planToday('paid', '2027-01-31')), reminder: REMINDER }
    vi.spyOn(api, 'getJson').mockResolvedValue(plan)
    await loadPlanAndReminder()
    expect(ownPlan.reminder).toEqual(REMINDER)
  })

  it('tells Ava which one was seen, and hides it at once', async () => {
    ownPlan.reminder = REMINDER
    const seen = vi.spyOn(api, 'postJson').mockResolvedValue({ status: 'seen' })
    await closePlanReminder()
    expect(seen).toHaveBeenCalledWith('/api/plan/reminder-seen', { kind: 'ends_soon', ends_on: '2027-01-31' })
    expect(ownPlan.reminder).toBeNull()
  })

  it('stays closed on the page when Ava can’t be told, to come back next visit', async () => {
    ownPlan.reminder = REMINDER
    vi.spyOn(api, 'postJson').mockRejectedValue(new Error('offline'))
    await closePlanReminder()
    await flushPromises()
    expect(ownPlan.reminder).toBeNull()
  })
})
