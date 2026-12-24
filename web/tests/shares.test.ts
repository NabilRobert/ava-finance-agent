// Shares of a whole as whole percents (lib/shares.ts): never more than a point from the true
// share, never 0% for something, "<1%" under 1%, 100% only for all of it, and adding up to
// 100 by largest remainder within those.
import { describe, expect, it } from 'vitest'
import { sharePercents, type SharePart, type ShownPercent } from '@/lib/shares'

const ungrouped = (values: number[]): SharePart[] => values.map((value) => ({ value, group: 'all' }))
const partsOf = (values: number[]): ShownPercent[] => sharePercents(ungrouped(values)).parts

// One big part beside `count` small ones, each `small` of `big`, all in one group.
const bigBesideSmall = (big: number, small: number, count: number): number[] => [
  big,
  ...Array.from({ length: count }, () => small),
]

// A shown percent is within a point of the exact one; "<1%" is shown only under 1%.
function expectWithinAPoint(values: number[]): void {
  const whole = values.reduce((sum, value) => sum + value, 0)
  partsOf(values).forEach((shown, index) => {
    const exact = ((values[index] ?? 0) / whole) * 100
    if (shown === 'underOne') expect(exact).toBeLessThan(1)
    else expect(Math.abs(shown - exact)).toBeLessThan(1)
  })
}

describe('a share', () => {
  // Three thirds each round down to 33%, 99% in all; the point left over goes to a part.
  it('adds up to 100 with the others, the point left over going to the part that lost most', () => {
    expect(partsOf([1, 1, 1])).toEqual([34, 33, 33])
    expect(partsOf([125, 250, 625])).toEqual([12, 25, 63]) // 12.5 and 62.5 tie: the bigger part gets it
  })

  it('reads "<1%" under 1%, never 0% or 1%', () => {
    expect(partsOf([1_295_001, 400_000_000])).toEqual(['underOne', 99])
  })

  // 995 of 1,000 rounds to 100%, which would say there is nothing else beside it.
  it('reads 100% only when it is all of the whole', () => {
    expect(partsOf([995, 5])).toEqual([99, 'underOne'])
    expect(partsOf([5, 0])).toEqual([100, 0])
  })

  it('is none when there is nothing', () => {
    expect(partsOf([0, 0])).toEqual([0, 0])
    expect(partsOf([])).toEqual([])
  })

  // Twenty kinds just under 1% beside one big one: counted at 1% each they would take 20
  // points from the big one; rounded to 100 without them they would add 20 to it.
  it('stays within a point of its true share, however many small parts sit beside it', () => {
    expectWithinAPoint(bigBesideSmall(9_600, 44, 9))
    expectWithinAPoint(bigBesideSmall(8_020, 99, 20))
    expectWithinAPoint(bigBesideSmall(2_000_000_000, 500_000, 20))
    expectWithinAPoint([106, 106, 106, 682])
  })
})

describe('a group’s heading', () => {
  const liquidAndNot = (liquid: number[], notLiquid: number[]): SharePart[] => [
    ...liquid.map((value) => ({ value, group: 'liquid' })),
    ...notLiquid.map((value) => ({ value, group: 'notLiquid' })),
  ]

  it('is the sum of its rows when none of them reads "<1%"', () => {
    const { parts, groups } = sharePercents(liquidAndNot([106, 106, 106], [682]))
    expect(parts).toEqual([11, 11, 10, 68])
    expect([...groups.values()]).toEqual([32, 68])
  })

  // Eight liquid kinds of 0.44% each: every row reads "<1%", but together they are 3.6%.
  it('keeps the share of its "<1%" rows, so it stays within a point of its true share', () => {
    const { parts, groups } = sharePercents(liquidAndNot(bigBesideSmall(44, 44, 7), [9_600, 44]))
    expect(parts).toEqual([...Array.from({ length: 8 }, () => 'underOne'), 96, 'underOne'])
    expect([...groups.values()]).toEqual([4, 96])
  })

  it('reads "<1%" when the whole group is under 1%', () => {
    const { groups } = sharePercents(liquidAndNot([4_600, 3_000], [2_000_000]))
    expect([...groups.values()]).toEqual(['underOne', 99])
  })

  // Non-liquid 60.3% + 39.4% beside liquid 0.3%: the heading reads 99%, not 100% (bug 98).
  it('is never less than its rows make, when it is capped at 99%', () => {
    const { parts, groups } = sharePercents(liquidAndNot([30], [6_030, 3_940]))
    expect(parts).toEqual(['underOne', 60, 39])
    expect([...groups.values()]).toEqual(['underOne', 99])
  })

  it('reads 100% only when its group is all of the whole', () => {
    expect([...sharePercents(liquidAndNot([995, 5], [])).groups.values()]).toEqual([100])
  })
})
