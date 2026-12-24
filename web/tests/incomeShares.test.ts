// Home's month (desktop card and phone top): what was spent and what's left, each as a share
// of income (lib/highlights.ts: incomeShareWords). Plain rounding, so either can pass 100%;
// going over income is said in words; with no income there is no share at all.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { i18n } from '@/i18n'
import HomePhoneTop from '@/components/home/HomePhoneTop.vue'
import MonthCard from '@/components/insights/MonthCard.vue'
import { incomeShareWords } from '@/lib/highlights'

const t = i18n.global.t as (key: string, params?: Record<string, unknown>) => string

describe('the shares of income', () => {
  it('say what was spent and what was kept', () => {
    expect(incomeShareWords(1_000_000, 640_000, t)).toEqual({ spent: '64% of income', outcome: 'Kept 36% of income' })
  })

  it('say going over income in words, not with a minus sign', () => {
    expect(incomeShareWords(1_000_000, 1_120_000, t)).toEqual({
      spent: '112% of income',
      outcome: 'Over income by 12%',
    })
  })

  it('make 100 between them, as shares of a whole do', () => {
    // 12.5 and 87.5, rounded apart once read 13% and 88%; shares.ts breaks the tie.
    expect(incomeShareWords(200, 25, t)).toEqual({ spent: '12% of income', outcome: 'Kept 88% of income' })
  })

  it('read a little spending as under 1%, never 0%, and never keep 100% with spending', () => {
    expect(incomeShareWords(10_000_000, 30_000, t)).toEqual({ spent: '<1% of income', outcome: 'Kept 99% of income' })
  })

  it('keep all of it only when nothing was spent', () => {
    expect(incomeShareWords(1_000_000, 0, t)).toEqual({ spent: '0% of income', outcome: 'Kept 100% of income' })
  })

  it('say going over by a little as under 1%, never 0%', () => {
    expect(incomeShareWords(1_000_000, 1_003_000, t).outcome).toBe('Over income by <1%')
  })

  it('are none with no income', () => {
    expect(incomeShareWords(0, 50_000, t)).toEqual({ spent: null, outcome: null })
  })
})

const PHONE = { name: null, monthName: 'December', previousName: 'November', currency: 'IDR', change: null }

describe("Home's month", () => {
  it('shows both shares on the desktop card', () => {
    const props = { month: 'December', spent: 640_000, earned: 1_000_000, currency: 'IDR', showShares: true }
    const card = mount(MonthCard, { props })
    expect(card.get('[data-test=spent-share]').text()).toBe('64% of income')
    expect(card.get('[data-test=outcome-share]').text()).toBe('Kept 36% of income')
  })

  it("shows spending's share in its tile and what's left under the header on a phone", () => {
    const top = mount(HomePhoneTop, {
      props: { ...PHONE, spent: 640_000, earned: 1_000_000 },
      global: { stubs: ['RouterLink'] },
    })
    expect(top.text()).toContain('64% of income')
    expect(top.get('[data-test=outcome-share]').text()).toBe('Kept 36% of income')
  })

  it('shows no share on a phone while the month loads', () => {
    const props = { ...PHONE, spent: 640_000, earned: 1_000_000, isLoading: true }
    const top = mount(HomePhoneTop, { props, global: { stubs: ['RouterLink'] } })
    expect(top.text()).not.toContain('of income')
  })
})
