// Money as people read it, in rupiah or yen (D39). Amounts arrive as whole units, never
// floats, and the two currencies are never added together or converted.

export type Currency = 'IDR' | 'JPY'

const rupiah = new Intl.NumberFormat('id-ID')
const yen = new Intl.NumberFormat('en-US') // ¥1,200: commas, as yen is written

export function formatMoney(amountMinor: number, currency: string = 'IDR'): string {
  if (currency === 'JPY') return `¥${yen.format(amountMinor)}`
  return `Rp${rupiah.format(amountMinor)}`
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

const SYMBOLS: Record<Currency, string> = { IDR: 'Rp', JPY: '¥' }
export const CURRENCIES = Object.keys(SYMBOLS) as Currency[] // Yosan's currencies, in this order

export function currencySymbol(currency: string): string {
  return SYMBOLS[currency as Currency] ?? currency
}

// An amount as a form field holds it, without its symbol: "87.500", or "1,200" for yen.
export function amountForInput(amountMinor: number, currency: string): string {
  return formatMoney(amountMinor, currency).slice(currencySymbol(currency).length)
}

// "35.000", "35000" or "Rp 35.000" typed into the form → 35000; anything else → null.
export function rupiahFromInput(text: string): number | null {
  return wholeAmount(text.replace(/^\s*rp\s*/i, '').replace(/[.\s]/g, ''))
}

// "1,200", "1200" or "¥ 1200" → 1200. Yen has no cents, so a dot is not a decimal point.
export function yenFromInput(text: string): number | null {
  return wholeAmount(text.replace(/^\s*[¥￥]\s*/, '').replace(/[,.\s]/g, ''))
}

export function amountFromInput(text: string, currency: string): number | null {
  return currency === 'JPY' ? yenFromInput(text) : rupiahFromInput(text)
}

function wholeAmount(digits: string): number | null {
  if (!/^\d+$/.test(digits)) return null
  const amount = Number(digits)
  return amount > 0 ? amount : null
}

const MILLION = 1_000_000
const THOUSAND = 1_000
const compact = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })

// Big round rupiah as people say them: "Rp4,25 jt", "Rp850 rb"; small ones in full. Yen is
// always in full: "jt" and "rb" are rupiah words.
export function formatCompact(amountMinor: number, currency: string = 'IDR'): string {
  if (currency === 'JPY') return formatMoney(amountMinor, currency)
  if (Math.abs(amountMinor) >= MILLION) return `Rp${compact.format(amountMinor / MILLION)} jt`
  if (Math.abs(amountMinor) >= 100 * THOUSAND) return `Rp${compact.format(Math.round(amountMinor / THOUSAND))} rb`
  return formatMoney(amountMinor)
}
