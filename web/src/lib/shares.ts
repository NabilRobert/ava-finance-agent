// Whole percents for the parts of a whole and for the groups they sit in, as the Assets page
// shows each kind's share of what is owned under a Liquid and a Non-liquid heading (D95).
// Three promises: a shown percent is never more than a point from the true share; a part
// above nothing never reads 0% (one under 1% reads "<1%", ShownPercent 'underOne'); and only
// all of the whole reads 100%. Within those, the shares add up to 100 (largest remainder).
// A heading is its own true share rounded, which is the sum of its rows whenever none of them
// reads "<1%"; when some do, their share is still in the heading, so it stays honest.
import type { Translate } from './holdingLines'

// A share as shown: a whole percent, or 'underOne' for one above 0 and under 1%.
export type ShownPercent = number | 'underOne'

// One part of the whole: its value and the key of the group it is listed under.
export interface SharePart {
  value: number
  group: string
}

export interface SharePercents {
  parts: ShownPercent[] // in the order of the parts given
  groups: Map<string, ShownPercent> // by group key; a group with no parts is not in it
}

const WHOLE_PERCENT = 100
const NEARLY_ALL = WHOLE_PERCENT - 1

// One share being rounded: its exact percent and the whole percent it will show.
interface Slot {
  exact: number
  percent: number
}

const sumOf = (numbers: readonly number[]): number => numbers.reduce((sum, number) => sum + number, 0)
const isUnderOne = (exact: number): boolean => exact > 0 && exact < 1

// The share shown furthest below its exact percent; on a tie, the bigger one. A share already
// shown above its exact percent is never picked again, so none moves more than a point.
function mostBehind(slots: Slot[]): Slot | undefined {
  const behind = slots.filter((slot) => slot.exact > slot.percent)
  return behind.sort((a, b) => b.exact - b.percent - (a.exact - a.percent) || b.exact - a.exact)[0]
}

// Each exact percent rounded down, then 1 more for those that lost most, until they make
// `target` (largest remainder) or none is left below its exact percent.
function roundToTotal(exacts: readonly number[], target: number): number[] {
  const slots = exacts.map((exact) => ({ exact, percent: Math.floor(exact) }))
  let leftover = target - sumOf(slots.map((slot) => slot.percent))
  for (let slot = mostBehind(slots); slot && leftover > 0; slot = mostBehind(slots)) {
    slot.percent += 1
    leftover -= 1
  }
  return slots.map((slot) => slot.percent)
}

// A rounded percent as shown: "<1%" under 1%, and at most 99% for anything short of all of it.
function shownAs(percent: number, exact: number): ShownPercent {
  if (isUnderOne(exact)) return 'underOne'
  return exact < WHOLE_PERCENT ? Math.min(NEARLY_ALL, percent) : percent
}

// One group's rows, rounded to make the group's heading. A row under 1% counts as 0 and reads
// "<1%"; since no row moves more than a point, rows beside "<1%" ones may make a little less.
function groupRows(exacts: readonly number[], heading: number): ShownPercent[] {
  const counted = exacts.map((exact) => (isUnderOne(exact) ? 0 : exact))
  return roundToTotal(counted, heading).map((percent, row) => shownAs(percent, exacts[row] ?? 0))
}

export function sharePercents(parts: readonly SharePart[]): SharePercents {
  const values = parts.map((part) => Math.max(0, part.value))
  const whole = sumOf(values)
  const exactOf = (value: number): number => (whole > 0 ? (value / whole) * WHOLE_PERCENT : 0)
  const keys = [...new Set(parts.map((part) => part.group))]
  const members = keys.map((key) => parts.flatMap((part, index) => (part.group === key ? [index] : [])))
  const groupExacts = members.map((indexes) => exactOf(sumOf(indexes.map((index) => values[index] ?? 0))))
  const headings = roundToTotal(groupExacts, whole > 0 ? WHOLE_PERCENT : 0)
  const shown: ShownPercent[] = parts.map(() => 0)
  const groups = new Map<string, ShownPercent>()
  keys.forEach((key, group) => {
    const indexes = members[group] ?? []
    // The heading as shown, capped at 99 short of all of it, is what the rows make (bug 98):
    // rounded to the uncapped 100, they would sit over "99%".
    const heading = shownAs(headings[group] ?? 0, groupExacts[group] ?? 0)
    const rows = groupRows(
      indexes.map((index) => exactOf(values[index] ?? 0)),
      heading === 'underOne' ? 0 : heading,
    )
    indexes.forEach((index, row) => {
      shown[index] = rows[row] ?? 0
    })
    groups.set(key, heading)
  })
  return { parts: shown, groups }
}

// "33%", or "<1%" in the reader's language.
export function percentText(percent: ShownPercent, t: Translate): string {
  return percent === 'underOne' ? t('assets.liquid.underOne') : t('assets.liquid.percent', { pct: percent })
}

// One amount as a percent of another that it isn't a part of (what is owed against what is
// owned): whole percents, "<1%" above 0 and under 1, never 100% short of all of it, and past
// 100 when it is more. None with nothing to compare against.
export function ratioPercent(amount: number, against: number): ShownPercent | null {
  if (against <= 0 || amount < 0) return null
  const exact = (amount / against) * WHOLE_PERCENT
  return shownAs(Math.round(exact), exact)
}
