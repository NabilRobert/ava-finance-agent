// Money as people read it. Amounts arrive in whole minor units, never floats:
// for rupiah that is whole rupiah.

const MINOR_UNITS_PER_MAJOR: Record<string, number> = { IDR: 1, USD: 100 }
const rupiah = new Intl.NumberFormat('id-ID')

export function formatMoney(amountMinor: number, currency: string): string {
  if (currency === 'IDR') return `Rp${rupiah.format(amountMinor)}`
  const major = amountMinor / (MINOR_UNITS_PER_MAJOR[currency] ?? 1)
  return `${major.toFixed(2)} ${currency}`
}

// "35.000", "35000" or "Rp 35.000" typed into the form → 35000; anything else → null.
export function rupiahFromInput(text: string): number | null {
  const digits = text.replace(/^\s*rp\s*/i, '').replace(/[.\s]/g, '')
  if (!/^\d+$/.test(digits)) return null
  const amount = Number(digits)
  return amount > 0 ? amount : null
}

const MILLION = 1_000_000
const THOUSAND = 1_000
const compact = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 })

// Big round figures as people say them: "Rp4,25 jt", "Rp850 rb"; small ones in full.
export function formatCompact(amountMinor: number): string {
  if (Math.abs(amountMinor) >= MILLION) return `Rp${compact.format(amountMinor / MILLION)} jt`
  if (Math.abs(amountMinor) >= 100 * THOUSAND) return `Rp${compact.format(Math.round(amountMinor / THOUSAND))} rb`
  return formatMoney(amountMinor, 'IDR')
}
