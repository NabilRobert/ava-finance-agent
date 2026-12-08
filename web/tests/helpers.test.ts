import { describe, expect, it } from 'vitest'
import { ApiError } from '@/lib/api'
import { busiestWeekday, dailyTotals } from '@/lib/chart'
import { citedEntryIds } from '@/lib/citations'
import { greetingKey, monthName } from '@/lib/dates'
import { failureMessage } from '@/lib/failure'
import { formatCompact } from '@/lib/money'
import { addMonths, periodRange, sameDaysLastMonth } from '@/lib/month'
import { usePageTurn } from '@/lib/pageTurn'
import type { Router } from 'vue-router'
import type { Entry } from '@/lib/types'

const FIFTH_OF_DECEMBER = new Date('2026-12-05T09:00:00Z')

describe('periods on Home', () => {
  it('steps back across a year end', () => {
    expect(addMonths('2026-01', -2)).toBe('2025-11')
  })

  it('this month is the whole month, so an entry dated later in it counts', () => {
    expect(periodRange('month', FIFTH_OF_DECEMBER)).toEqual({ date_from: '2026-12-01', date_to: '2026-12-31' })
  })

  it('last month is the whole of it', () => {
    expect(periodRange('last', FIFTH_OF_DECEMBER)).toEqual({ date_from: '2026-11-01', date_to: '2026-11-30' })
  })

  it('this month is the month on this device, not UTC', () => {
    const justAfterMidnight = new Date(2026, 11, 1, 0, 30) // local time, on the 1st
    expect(periodRange('month', justAfterMidnight).date_from).toBe('2026-12-01')
  })

  it('three months start two months back', () => {
    expect(periodRange('quarter', FIFTH_OF_DECEMBER)).toEqual({ date_from: '2026-10-01', date_to: '2026-12-31' })
  })

  it('compares with the same days of last month, cut to a shorter month', () => {
    expect(sameDaysLastMonth(FIFTH_OF_DECEMBER)).toEqual({ date_from: '2026-11-01', date_to: '2026-11-05' })
    expect(sameDaysLastMonth(new Date('2026-03-31T09:00:00Z'))).toEqual({
      date_from: '2026-02-01',
      date_to: '2026-02-28',
    })
  })
})

describe('words for dates', () => {
  it('names a month in the interface language', () => {
    expect(monthName('id', '2026-12')).toBe('Desember')
    expect(monthName('en', '2026-12')).toBe('December')
  })

  it('greets by the hour', () => {
    expect(greetingKey(new Date(2026, 11, 5, 8))).toBe('morning')
    expect(greetingKey(new Date(2026, 11, 5, 13))).toBe('midday')
    expect(greetingKey(new Date(2026, 11, 5, 16))).toBe('afternoon')
    expect(greetingKey(new Date(2026, 11, 5, 20))).toBe('evening')
  })
})

describe('compact money', () => {
  it('says big figures in jt and rb, small ones in full', () => {
    expect(formatCompact(4_250_000)).toBe('Rp4,25 jt')
    expect(formatCompact(850_000)).toBe('Rp850 rb')
    expect(formatCompact(35_000)).toBe('Rp35.000')
  })
})

describe('an answer’s sources', () => {
  it('lists each cited entry once, in the order cited', () => {
    const id = '0f8b3c1e-1111-4a2b-9c3d-000000000001'
    const other = '0f8b3c1e-1111-4a2b-9c3d-000000000002'
    expect(citedEntryIds(`Rp57.000 [entry:${id}] [entry:${other}] [entry:${id}]`)).toEqual([id, other])
    expect(citedEntryIds('No entries this month.')).toEqual([])
  })
})

describe('a failed call', () => {
  it("gives Yosan's reason, or says Yosan can't be reached", () => {
    expect(failureMessage(new ApiError(403, 'not_a_member'))).toBe('Yosan refused: not_a_member')
    expect(failureMessage(new TypeError('fetch failed'))).toBe("Yosan can't be reached right now.")
    expect(failureMessage(new ApiError(429, 'rate_limited'))).toBe(
      'That’s a lot at once. Give it a few minutes and try again.',
    )
  })
})

describe('the page turn', () => {
  it('turns forward on a new page and back when going back', () => {
    const hooks: (() => void)[] = []
    const router = { afterEach: (hook: () => void) => hooks.push(hook) } as unknown as Router
    window.history.replaceState({ position: 3 }, '')
    const turn = usePageTurn(router)
    const moveTo = (position: number): void => {
      window.history.replaceState({ position }, '')
      hooks.forEach((hook) => hook())
    }
    moveTo(4)
    expect(turn.value).toBe('page-turn')
    moveTo(3)
    expect(turn.value).toBe('page-turn-back')
  })
})

describe('a business by day', () => {
  const sale = (date: string, amount: number): Entry => ({
    ...{ entry_id: `${date}-${amount}`, transaction_name: 'x', amount_minor: amount, currency: 'IDR' },
    ...{ occurred_on: date, direction: 'income', category: null },
  })

  it('totals each of the last days, empty ones included', () => {
    const days = dailyTotals([sale('2026-12-05', 300), sale('2026-12-05', 200)], '2026-12-05', 3)
    expect(days.map((d) => [d.date, d.income])).toEqual([
      ['2026-12-03', 0],
      ['2026-12-04', 0],
      ['2026-12-05', 500],
    ])
  })

  it('finds the busiest weekday, and none without sales', () => {
    const days = dailyTotals([sale('2026-12-05', 900), sale('2026-12-04', 100)], '2026-12-05', 7)
    expect(busiestWeekday(days)).toBe(6) // 5 Dec 2026 is a Saturday
    expect(busiestWeekday(dailyTotals([], '2026-12-05', 7))).toBeNull()
  })
})
