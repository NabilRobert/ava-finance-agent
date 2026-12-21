// The units a holding is counted in (D52, src/ava/holdings/asset_units.py): the listed currencies with
// their minor digits and the symbol people know, and gold and silver in grams. Amounts arrive
// as whole minor units: cents of a currency (rupiah and yen have none), milligrams of a
// metal. This file writes them as people read them ("US$500,00", "7,5 g") and reads what
// they type back into minor units. Rupiah and yen go through lib/money.ts, as everywhere.
import {
  MINUS,
  NUMBER_LOCALES,
  amountForInput,
  amountFromInput,
  countableAmount,
  formatMoney,
  type Currency,
} from './money'
import { LOCALES, type Lang } from './preferences'

export interface HoldingUnit {
  code: string
  digits: number // minor digits: 2 for cents, 3 for milligrams in a gram
  symbol: string // before a currency's number; after a metal's ("10 g")
  isMetal: boolean
}

function currency(code: string, digits: number, symbol: string): HoldingUnit {
  return { code, digits, symbol, isMetal: false }
}

// More are added when asked (D52); the server lists the same ones.
export const CURRENCY_UNITS: readonly HoldingUnit[] = [
  currency('IDR', 0, 'Rp'),
  currency('JPY', 0, '¥'),
  currency('USD', 2, 'US$'),
  currency('SGD', 2, 'S$'),
  currency('EUR', 2, '€'),
  currency('AUD', 2, 'A$'),
  currency('CNY', 2, 'CN¥'),
  currency('MYR', 2, 'RM'),
  currency('SAR', 2, 'SR'),
]
const GRAM = 'g'
export const METAL_UNITS: readonly HoldingUnit[] = [
  { code: 'XAU', digits: 3, symbol: GRAM, isMetal: true },
  { code: 'XAG', digits: 3, symbol: GRAM, isMetal: true },
]
export const HOLDING_UNITS: readonly HoldingUnit[] = [...CURRENCY_UNITS, ...METAL_UNITS]
const HOME_CURRENCIES = ['IDR', 'JPY']

export function unitOf(code: string): HoldingUnit {
  return HOLDING_UNITS.find((unit) => unit.code === code) ?? currency(code, 0, code)
}

const isHome = (code: string): boolean => HOME_CURRENCIES.includes(code)
const signOf = (amount: number): string => (amount < 0 ? MINUS : '')

// "Rp24.500.000", "US$500,00", "10 g", "7,5 g": a holding's own amount.
export function formatOwnAmount(amountMinor: number, code: string, lang: Lang): string {
  if (isHome(code)) return formatMoney(amountMinor, code)
  const unit = unitOf(code)
  const whole = Math.abs(amountMinor) / 10 ** unit.digits
  const number = new Intl.NumberFormat(LOCALES[lang], {
    minimumFractionDigits: unit.isMetal ? 0 : unit.digits,
    maximumFractionDigits: unit.digits,
  }).format(whole)
  return unit.isMetal ? `${signOf(amountMinor)}${number} ${GRAM}` : `${signOf(amountMinor)}${unit.symbol}${number}`
}

const PRICE_CENTS = 2 // a small price shows its cents when it has some: "¥21.35/CN¥"
// From here up, cents are noise next to the price (Rp2.206.484/g, not Rp2.206.484,10/g);
// below it they still matter (a yen is about Rp106,50).
const WHOLE_PRICE_FROM = 100
// Below one, cents round a rate away (a rupiah is about ¥0.0094, not ¥0.01), so it shows
// its first significant digits instead: enough to keep it within 1% of the true rate.
const CENTS_PRICE_FROM = 1
const SMALL_PRICE_DIGITS = 3

// How many digits a price shows, by its size.
function priceDigits(value: number): Intl.NumberFormatOptions {
  if (Number.isInteger(value) || value >= WHOLE_PRICE_FROM) return { maximumFractionDigits: 0 }
  if (value >= CENTS_PRICE_FROM) return { minimumFractionDigits: PRICE_CENTS, maximumFractionDigits: PRICE_CENTS }
  return { maximumSignificantDigits: SMALL_PRICE_DIGITS }
}

// "Rp1.642.350/g", "Rp16.215,40/US$", "¥0.0094/Rp": a price in the home currency for one
// whole unit.
export function formatUnitPrice(price: string, home: Currency, code: string): string {
  const value = Number(price)
  const number = new Intl.NumberFormat(NUMBER_LOCALES[home], priceDigits(value)).format(value)
  const symbol = unitOf(home).symbol
  return `${symbol}${number}/${unitOf(code).symbol}`
}

// The interface language's decimal mark: "," in Indonesian, "." in English and Japanese.
function decimalMarkOf(lang: Lang): string {
  const parts = new Intl.NumberFormat(LOCALES[lang]).formatToParts(1.5)
  return parts.find((part) => part.type === 'decimal')?.value ?? '.'
}

const MARKS = /[.,]/g
const otherMark = (mark: string): string => (mark === '.' ? ',' : '.')

// "1.000.000" or "12,500": thousands in groups of three, as a language writes them.
function isGrouped(text: string, mark: string): boolean {
  const [head = '', ...groups] = text.split(mark)
  return groups.length > 0 && /^[1-9]\d{0,2}$/.test(head) && groups.every((group) => /^\d{3}$/.test(group))
}

function splitOnce(text: string, mark: string): [string, string] | null {
  const [whole = '', fraction = '', extra] = text.split(mark)
  return extra === undefined ? [whole, fraction] : null
}

// "1.250,5" or "1,250.5": the last mark is the decimal one, the other makes the groups.
function partsWithBothMarks(bare: string): [string, string] | null {
  const decimal = bare.lastIndexOf('.') > bare.lastIndexOf(',') ? '.' : ','
  const group = otherMark(decimal)
  const parts = splitOnce(bare, decimal)
  if (!parts || !isGrouped(parts[0], group)) return null
  return [parts[0].split(group).join(''), parts[1]]
}

// The whole and fraction digits of a number typed with "." or ",". The phone's decimal
// keyboard shows its region's mark, not the interface language's, so "0.5" g may come from
// an Indonesian screen. With both marks, the last is the decimal one ("1.250,5"). The
// language's decimal mark is decimal; its other mark is thousands when it makes groups of
// three ("1.000", as inputFromMinor fills the field), else one of it is the decimal mark.
// Anything else ("1.2.3") can't be read safely: null.
function numberParts(bare: string, lang: Lang): [string, string] | null {
  const marks = new Set(bare.match(MARKS) ?? [])
  const decimal = decimalMarkOf(lang)
  if (marks.size === 0) return [bare, '']
  if (marks.size === 2) return partsWithBothMarks(bare)
  const [mark = decimal] = marks
  if (mark !== decimal && isGrouped(bare, mark)) return [bare.split(mark).join(''), '']
  return splitOnce(bare, mark)
}

// What someone typed, in the holding's unit, as minor units: "7,5" grams → 7500, "500" dollars
// → 50000. Null for anything that isn't a positive number with at most the unit's digits.
export function minorFromInput(text: string, code: string, lang: Lang): number | null {
  if (isHome(code)) return amountFromInput(text, code)
  const unit = unitOf(code)
  const parts = numberParts(text.replace(unit.symbol, '').replace(/\s/g, ''), lang)
  if (!parts) return null
  const [whole, fraction] = parts
  if (!/^\d+$/.test(whole) || !/^\d*$/.test(fraction)) return null
  if (fraction.length > unit.digits) return null
  const minor = Number(whole) * 10 ** unit.digits + Number(fraction.padEnd(unit.digits, '0'))
  return countableAmount(minor)
}

// A stored amount as its field shows it, without its symbol: "87.500", "500,00", "7,5".
export function inputFromMinor(amountMinor: number, code: string, lang: Lang): string {
  if (isHome(code)) return amountForInput(amountMinor, code)
  const unit = unitOf(code)
  return new Intl.NumberFormat(LOCALES[lang], {
    minimumFractionDigits: unit.isMetal ? 0 : unit.digits,
    maximumFractionDigits: unit.digits,
  }).format(amountMinor / 10 ** unit.digits)
}

// The units a kind may be counted in: its metal; for foreign currency, any listed currency
// but the home one; for everything else, any listed currency.
export function unitsForKind(kind: string, home: string, metal: string | undefined): string[] {
  if (metal) return [metal]
  const currencies = CURRENCY_UNITS.map((unit) => unit.code)
  return kind === 'foreign_currency' ? currencies.filter((code) => code !== home) : currencies
}
