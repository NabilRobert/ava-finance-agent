// A holding's line as the Assets page writes it (boards Aset, AsetDrawer, D52, D54): its kind
// and own amount, the price used with its time and source, the marks (an estimate from the
// person's own rate, a stale price, no price yet), and the "by kind" breakdown. Yosan works
// out every value (D54); this only words them, so the page, /aset and Ask can't disagree.
// Yosan also says which holdings are liquid (D95); the breakdown groups by it.
import type { HoldingDetail, Worth, WorthLine } from './assets'
import { familyLook } from './categories'
import { choiceOf, customKindOf, kindName, type CustomKind } from './customKinds'
import { shortMonthYear } from './dates'
import { OWED_COLOUR, SHARE_COLOURS, type HoldingKind, type HoldingSide } from './holdingKinds'
import { formatOwnAmount, formatUnitPrice } from './holdingUnits'
import { MINUS, formatMoney, type Currency } from './money'
import { dayAndTime, shortDate } from './month'
import { LOCALES, type Lang } from './preferences'
import { sharePercents, type SharePercents, type ShownPercent } from './shares'

export type Translate = (key: string, params?: Record<string, unknown>) => string

// The sources' own names, which aren't translated (D53).
export const PRICE_SOURCES: Record<string, string> = {
  goldprice_dev: 'goldprice.dev',
  frankfurter: 'Frankfurter',
  fawazahmed0: 'fawazahmed0',
}
// goldprice.dev's terms ask for a visible link wherever its prices show (D53).
export const CREDITED_SOURCE = 'goldprice_dev'
export const CREDIT_URL = 'https://goldprice.dev'
export const FETCH_EVERY_HOURS = 6 // the price fetch's schedule (D53)
const DAY_MS = 86_400_000
const BASIS_POINTS = 100 // in a percent

export function sourceName(source: string | null): string {
  return source ? (PRICE_SOURCES[source] ?? source) : ''
}

// "+36,9%", "−15%": a percent with its sign and a true minus.
export function formatSignedPercent(percent: number, lang: Lang, mostDigits: number): string {
  const number = new Intl.NumberFormat(LOCALES[lang], { maximumFractionDigits: mostDigits, signDisplay: 'exceptZero' })
  return `${number.format(percent).replace('-', MINUS)}%`
}

const RATE_DIGITS = 2 // a rate is kept in basis points: 8.25%
const CHANGE_DIGITS = 1 // "+36,9%" since buying (board AsetDrawer)

// "+8%", "−15%", "+2,5%": the person's own yearly rate.
export function formatRate(bps: number, lang: Lang): string {
  return formatSignedPercent(bps / BASIS_POINTS, lang, RATE_DIGITS)
}

// The line's value in the home currency: owed below zero; "—" with no price yet.
export function lineValue(line: WorthLine, home: Currency): string {
  if (line.value === null) return '—'
  return formatMoney(line.side === 'owed' ? -line.value : line.value, home)
}

// "Emas · 10 g", or for an estimate "Properti · Diketik Rp300.000.000 · 14 Mar"; a custom
// kind (D61) by its own name, "Saham · Rp15.000.000".
export function lineMeta(line: WorthLine, t: Translate, lang: Lang, kinds: readonly CustomKind[]): string {
  const kind = kindName(line, kinds, t)
  const amount = formatOwnAmount(line.amount_minor, line.unit, lang)
  if (!line.is_estimate) return t('assets.row.meta', { kind, amount })
  if (!line.amount_on) return t('assets.row.typedMeta', { kind, amount })
  return t('assets.row.typedMetaOn', { kind, amount, day: shortDate(line.amount_on, lang) })
}

// The line under it: the price used ("Rp1.642.350/g · 14 Des, 12:00 · goldprice.dev"), how an
// estimate grows, or when a typed amount was typed. Null when there is nothing to say.
export function lineDetail(line: WorthLine, t: Translate, lang: Lang, home: Currency): string | null {
  if (line.value === null) return null
  const amount = formatOwnAmount(line.amount_minor, line.unit, lang)
  if (line.is_estimate) return t('assets.row.estimate', { amount })
  if (line.price !== null && line.price_at !== null) return priceText(line, t, lang, home)
  return line.amount_on ? t('assets.row.typedOn', { day: shortDate(line.amount_on, lang) }) : null
}

export function priceText(line: WorthLine, t: Translate, lang: Lang, home: Currency): string {
  return t('assets.row.price', {
    price: formatUnitPrice(line.price ?? '0', home, line.unit),
    when: line.price_at ? dayAndTime(line.price_at, lang) : '',
    source: sourceName(line.price_source),
  })
}

export type MarkKind = 'estimate' | 'stale' | 'noPrice'
export interface LineMark {
  kind: MarkKind
  text: string
}

export function daysSince(iso: string, now: Date = new Date()): number {
  return Math.max(1, Math.floor((now.getTime() - new Date(iso).getTime()) / DAY_MS))
}

// The chips under a line: an estimate, a price over 3 days old, or no price yet.
export function lineMarks(line: WorthLine, t: Translate, lang: Lang, now: Date = new Date()): LineMark[] {
  const marks: LineMark[] = []
  if (line.is_estimate && line.yearly_rate_bps !== null) {
    marks.push({ kind: 'estimate', text: t('assets.marks.estimate', { rate: formatRate(line.yearly_rate_bps, lang) }) })
  }
  if (line.is_stale && line.price_at) {
    marks.push({ kind: 'stale', text: t('assets.marks.stale', { n: daysSince(line.price_at, now) }) })
  }
  if (line.value === null) marks.push({ kind: 'noPrice', text: t('assets.marks.noPrice') })
  return marks
}

export function linesOn(worth: Worth, side: HoldingSide): WorthLine[] {
  return worth.lines.filter((line) => line.side === side)
}

export function showsCredit(worth: Worth): boolean {
  return worth.lines.some((line) => line.price_source === CREDITED_SOURCE)
}

// The exchange-rate sources whose rates the lines used ("Frankfurter"), each once.
export function rateSources(worth: Worth): string[] {
  const used = worth.lines.map((line) => line.price_source).filter((source) => source && source !== CREDITED_SOURCE)
  return [...new Set(used)].map(sourceName)
}

export interface KindShare {
  key: string // the kind, or the custom kind's id; a kind split by liquid answers has two rows
  kind: HoldingKind
  customKind: CustomKind | undefined // the person's own kind (D61), named and coloured as they chose
  side: HoldingSide
  value: number // below zero for what is owed
  percent: ShownPercent // of its side's total: what is owned, or what is owed
  width: number // the bar's exact share, in percent
  colour: string
  isLiquid: boolean // grouped under "Liquid" (D95); false for what is owed
}

export type LiquidKey = 'liquid' | 'notLiquid'

// One side of the owned total's split (D95): its value and its share of what is owned.
export interface LiquidPart {
  key: LiquidKey
  value: number
  percent: ShownPercent
}

interface KindTotal {
  line: WorthLine // the first line of the kind, standing for all of them
  value: number
}

// One total per kind and liquid answer: a holding given its own answer (D103) can put part of
// a kind under the other heading, and the headings must make the Liquid tile.
function totalsByKind(lines: WorthLine[]): KindTotal[] {
  const totals = new Map<string, KindTotal>()
  for (const line of lines) {
    if (line.value === null) continue
    const key = `${choiceOf(line)}:${line.is_liquid}`
    const total = totals.get(key)
    if (total) total.value += line.value
    else totals.set(key, { line, value: line.value })
  }
  return [...totals.values()]
}

// The owned bar's colour: a custom kind's own colour, else the next by rank (SHARE_COLOURS).
function ownedColour(customKind: CustomKind | undefined, rank: number): string {
  if (customKind) return familyLook(customKind.colour).swatch
  return SHARE_COLOURS[Math.min(rank, SHARE_COLOURS.length - 1)] ?? OWED_COLOUR
}

function shareOf(total: KindTotal, kinds: readonly CustomKind[]): Omit<KindShare, 'percent' | 'width' | 'colour'> {
  const { line, value } = total
  const customKind = customKindOf(line, kinds)
  return {
    key: choiceOf(line),
    kind: line.kind,
    customKind,
    side: line.side,
    value: line.side === 'owed' ? -value : value,
    isLiquid: line.is_liquid,
  }
}

// Liquid kinds before the rest, so each group's rows sit together; biggest first in each.
function liquidFirstThenBiggest(a: KindTotal, b: KindTotal): number {
  if (a.line.is_liquid !== b.line.is_liquid) return a.line.is_liquid ? -1 : 1
  return b.value - a.value
}

const groupOf = (total: KindTotal): LiquidKey => (total.line.is_liquid ? 'liquid' : 'notLiquid')

// What is owned, by kind, liquid kinds first and biggest first within each (D95), with each
// kind's and each group's share of the owned total (lib/shares.ts).
function ownedByKind(worth: Worth): { owned: KindTotal[]; ownedTotal: number; percents: SharePercents } {
  const owned = totalsByKind(linesOn(worth, 'owned')).sort(liquidFirstThenBiggest)
  const ownedTotal = owned.reduce((sum, total) => sum + total.value, 0)
  const percents = sharePercents(owned.map((total) => ({ value: total.value, group: groupOf(total) })))
  return { owned, ownedTotal, percents }
}

// What is owned, split into liquid and not (D95), each with its share of what is owned (not
// of net worth, which debts can make smaller than either): the headings over "By kind".
export function liquidParts(worth: Worth): LiquidPart[] {
  const { groups } = ownedByKind(worth).percents
  return [
    { key: 'liquid', value: worth.liquid, percent: groups.get('liquid') ?? 0 },
    { key: 'notLiquid', value: worth.not_liquid, percent: groups.get('notLiquid') ?? 0 },
  ]
}

// What is owned, by kind, each with its share of the owned total; then what is owed, by
// kind, below zero, each with its share of what is owed (board Aset, "Menurut jenis"). Custom
// kinds are kinds of their own here, not folded into `other`.
export function kindShares(worth: Worth): KindShare[] {
  const { owned, ownedTotal, percents } = ownedByKind(worth)
  const shares: KindShare[] = owned.map((total, rank) => {
    const share = shareOf(total, worth.custom_kinds)
    const width = ownedTotal > 0 ? (total.value / ownedTotal) * 100 : 0
    return { ...share, percent: percents.parts[rank] ?? 0, width, colour: ownedColour(share.customKind, rank) }
  })
  const owed = totalsByKind(linesOn(worth, 'owed')).sort((a, b) => b.value - a.value)
  const owedPercents = sharePercents(owed.map((total) => ({ value: total.value, group: 'owed' }))).parts
  owed.forEach((total, rank) => {
    const share = shareOf(total, worth.custom_kinds)
    shares.push({ ...share, percent: owedPercents[rank] ?? 0, width: 0, colour: OWED_COLOUR })
  })
  return shares
}

// "Dibeli Rp12.000.000 Jan 2025, sekarang Rp16.423.500 (+36,9%)" (AS20): the change since
// buying, when the purchase was in the home currency and the holding has a value; otherwise
// just what was paid. Null when no purchase price was given.
export function purchaseText(detail: HoldingDetail, t: Translate, lang: Lang, home: Currency): string | null {
  const paid = detail.purchase_price_minor
  if (paid === null || !detail.purchase_currency) return null
  const price = formatOwnAmount(paid, detail.purchase_currency, lang)
  const bought = detail.purchase_on
    ? t('assets.drawer.boughtAt', { price, month: shortMonthYear(lang, detail.purchase_on.slice(0, 7)) })
    : t('assets.drawer.boughtFor', { price })
  const value = detail.line?.value ?? null
  const isComparable = value !== null && paid > 0 && detail.side === 'owned' && detail.purchase_currency === home
  if (!isComparable) return bought
  const change = formatSignedPercent(((value - paid) / paid) * 100, lang, CHANGE_DIGITS)
  return t('assets.drawer.compare', { bought, value: formatMoney(value, home), change })
}

// Each holding's share of its side's total, in the list's order (lib/shares.ts, so the shares
// make 100%); null for one with no value yet, which is in no total.
export function holdingShares(lines: readonly WorthLine[]): (ShownPercent | null)[] {
  const priced = lines.filter((line) => line.value !== null)
  const percents = sharePercents(priced.map((line) => ({ value: line.value ?? 0, group: line.side }))).parts
  const byId = new Map(priced.map((line, index) => [line.holding_id, percents[index] ?? 0]))
  return lines.map((line) => byId.get(line.holding_id) ?? null)
}
