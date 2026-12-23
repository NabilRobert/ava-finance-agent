// Money as people read it, in rupiah or yen (D39). Amounts arrive as whole units, never
// floats, and the two currencies are never added together or converted.
import { i18n } from '@/i18n'
import { LOCALES, type Lang } from './preferences'

export type Currency = 'IDR' | 'JPY'

const SYMBOLS: Record<Currency, string> = { IDR: 'Rp', JPY: '¥' }
export const CURRENCIES = Object.keys(SYMBOLS) as Currency[] // Yosan's currencies, in this order
// Yosan's first currency: a business's only one, the home currency until a person picks
// another, and how a missing or unknown code is shown.
export const DEFAULT_CURRENCY: Currency = 'IDR'

function isCurrency(code: string): code is Currency {
  return (CURRENCIES as string[]).includes(code)
}

// One of Yosan's currencies for any code, missing or unknown ones as DEFAULT_CURRENCY.
export function knownCurrency(code: string | undefined): Currency {
  return code !== undefined && isCurrency(code) ? code : DEFAULT_CURRENCY
}

// How each currency writes its numbers, whatever the interface language: rupiah with dots,
// yen with commas (¥1,200), as each is written at home.
export const NUMBER_LOCALES: Record<Currency, string> = { IDR: 'id-ID', JPY: 'en-US' }
const NUMBER_FORMATS = Object.fromEntries(
  CURRENCIES.map((currency) => [currency, new Intl.NumberFormat(NUMBER_LOCALES[currency])]),
) as Record<Currency, Intl.NumberFormat>

// A typical amount, as a form's placeholder shows it.
export const AMOUNT_EXAMPLES: Record<Currency, string> = { IDR: '25.000', JPY: '1,200' }
// The i18n key that says how to write an amount in each currency.
export const AMOUNT_HINT_KEYS: Record<Currency, string> = { IDR: 'draft.amountHint', JPY: 'draft.amountHintYen' }

// Below zero, a true minus goes before the symbol: "−Rp1.216.000", not "Rp-1.216.000".
export const MINUS = '\u2212'
const signOf = (amountMinor: number): string => (amountMinor < 0 ? MINUS : '')

export function formatMoney(amountMinor: number, currency: string = 'IDR'): string {
  const known = knownCurrency(currency)
  return `${signOf(amountMinor)}${SYMBOLS[known]}${NUMBER_FORMATS[known].format(Math.abs(amountMinor))}`
}

// The shape a total takes while it loads, which OdometerAmount shows as zeros
// ("Rp0.000.000.000") before the real figure rolls in: ten digits, the size of a billion, so
// every digit of any real total has a zero to roll up from.
const LOADING_SHAPE = 1_000_000_000

export function loadingAmount(currency: string = 'IDR'): string {
  return formatMoney(LOADING_SHAPE, currency)
}

// An amount for OdometerAmount: the figure, or its loading shape while it loads.
export function moneyText(amountMinor: number, currency: string = 'IDR', isLoading = false): string {
  return isLoading ? loadingAmount(currency) : formatMoney(amountMinor, currency)
}

export function currencySymbol(currency: string): string {
  return SYMBOLS[currency as Currency] ?? currency
}

// An amount as a form field holds it, without its symbol: "87.500", or "1,200" for yen.
export function amountForInput(amountMinor: number, currency: string): string {
  return formatMoney(amountMinor, currency).slice(currencySymbol(currency).length)
}

// Plain digits, or thousands grouped by the currency's own marks ("35.000", "1,200"). A
// mark anywhere else ("25000.00", "1,200.00") is a decimal point, not grouping: reading it as
// grouping would multiply the amount by a hundred, so such text is refused instead.
const RUPIAH_DIGITS = /^(\d+|\d{1,3}(\.\d{3})+)$/
const YEN_DIGITS = /^(\d+|\d{1,3}(,\d{3})+|\d{1,3}(\.\d{3})+)$/

// "35.000", "35000" or "Rp 35.000" typed into the form → 35000; anything else → null.
export function rupiahFromInput(text: string): number | null {
  return groupedAmount(text.replace(/^\s*rp\s*/i, ''), RUPIAH_DIGITS)
}

// "1,200", "1.200", "1200" or "¥ 1200" → 1200. Yen has no cents, so "1,200.00" is refused.
export function yenFromInput(text: string): number | null {
  return groupedAmount(text.replace(/^\s*[¥￥]\s*/, ''), YEN_DIGITS)
}

function groupedAmount(text: string, grouping: RegExp): number | null {
  const typed = text.replace(/\s/g, '')
  if (!grouping.test(typed)) return null
  return wholeAmount(typed.replace(/[.,]/g, ''))
}

export function amountFromInput(text: string, currency: string): number | null {
  return currency === 'JPY' ? yenFromInput(text) : rupiahFromInput(text)
}

function wholeAmount(digits: string): number | null {
  if (!/^\d+$/.test(digits)) return null
  return countableAmount(Number(digits))
}

// A typed amount as Yosan can keep it: above zero, and no bigger than the largest number
// JavaScript holds exactly, since past it "9007199254740993" silently becomes ...992.
export function countableAmount(amount: number): number | null {
  return amount > 0 && Number.isSafeInteger(amount) ? amount : null
}

// How each language shortens big round rupiah, biggest step first: the step's size, the
// smallest amount it applies to, and its unit word (i18n money.units).
// Indonesian says "Rp4,25 jt" and "Rp850 rb", English "Rp4.25m" and "Rp850k"; billions and
// trillions are "Rp1,2 M" / "Rp1.2bn" and "Rp3 T" / "Rp3tn", so a big total stays short on a
// chart's axis. Japanese counts in 万 (ten thousands), 億 (a hundred million) and 兆 (a
// trillion): "Rp425万", "Rp199億". Smaller amounts are in full.
interface CompactStep {
  unit: string
  size: number
  from: number
}
const TRILLION: CompactStep = { unit: 'biggest', size: 1_000_000_000_000, from: 1_000_000_000_000 }
const BILLION: CompactStep = { unit: 'bigger', size: 1_000_000_000, from: 1_000_000_000 }
const MILLION: CompactStep = { unit: 'big', size: 1_000_000, from: 1_000_000 }
const THOUSAND: CompactStep = { unit: 'small', size: 1_000, from: 100_000 }
const OKU: CompactStep = { unit: 'bigger', size: 100_000_000, from: 100_000_000 } // 億
const COMPACT_STEPS: Record<Lang, CompactStep[]> = {
  id: [TRILLION, BILLION, MILLION, THOUSAND],
  en: [TRILLION, BILLION, MILLION, THOUSAND],
  ja: [TRILLION, OKU, { unit: 'big', size: 10_000, from: 100_000 }],
}
const MOST_DECIMALS = 2

// A figure in a step's units, rounded as it is shown: thousands are whole ("850k"), bigger
// steps keep two decimals, so 999.996 million is said "Rp1bn", not "Rp1,000m". It divides by
// a whole number of rupiah (a hundredth of the step) before rounding, so a half stays exact:
// 1.005 * 100 is 100.4999… in floating point, which would round 1,005,000 down to "Rp1m".
function scaledTo(step: CompactStep, whole: number): number {
  const places = step === THOUSAND ? 1 : 10 ** MOST_DECIMALS
  return Math.round(whole / (step.size / places)) / places
}

// The biggest step a figure reaches, or none. Rounding can reach the step above: 999,600 is
// a thousand thousands, said "Rp1m", not "Rp1,000k".
function compactStepOf(whole: number, lang: Lang): CompactStep | undefined {
  const steps = COMPACT_STEPS[lang]
  const index = steps.findIndex((candidate) => whole >= candidate.from)
  const step = steps[index]
  const bigger = steps[index - 1]
  if (step && bigger && scaledTo(step, whole) * step.size >= bigger.from) return bigger
  return step
}

// Big round rupiah as people say them, in the reader's language (COMPACT_STEPS). Yen is
// always in full: the short words are for rupiah.
export function formatCompact(amountMinor: number, currency: string = 'IDR'): string {
  if (currency === 'JPY') return formatMoney(amountMinor, currency)
  const lang = i18n.global.locale.value as Lang
  const whole = Math.abs(amountMinor)
  const step = compactStepOf(whole, lang)
  if (!step) return formatMoney(amountMinor)
  const number = new Intl.NumberFormat(LOCALES[lang], { maximumFractionDigits: MOST_DECIMALS })
  return `${signOf(amountMinor)}Rp${number.format(scaledTo(step, whole))}${i18n.global.t(`money.units.${step.unit}`)}`
}
