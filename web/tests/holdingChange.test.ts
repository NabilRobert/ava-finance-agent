// The drawer's fields sent as a change (lib/holdingForm checkChange): what is cleared, a rate
// dropped for a priced kind, and only what the person changed since the drawer opened, so a
// field changed elsewhere meanwhile (a Telegram edit) isn't put back.
import { describe, expect, it } from 'vitest'
import { checkChange } from '@/lib/holdingForm'

const LAND = {
  name: 'Land',
  kind: 'property' as const,
  customKindId: '',
  description: 'A',
  purchasePrice: '',
  purchaseCurrency: 'IDR',
  purchaseOn: '',
  yearlyRate: '',
}

const BOUGHT = { ...LAND, purchasePrice: '300.000.000', purchaseOn: '2020-06-01', yearlyRate: '8' }

describe("the drawer's change", () => {
  it('sends only the name when only the name was edited', () => {
    expect(checkChange({ ...LAND, name: 'Land in Bogor' }, LAND, 'en').value).toEqual({ name: 'Land in Bogor' })
  })

  it('clears an optional field emptied', () => {
    const emptied = { ...BOUGHT, description: '', purchasePrice: '', purchaseOn: '', yearlyRate: '' }
    expect(checkChange(emptied, BOUGHT, 'id').value).toEqual({
      description: null,
      purchase_price_minor: null,
      purchase_currency: null,
      purchase_on: null,
      yearly_rate_bps: null,
    })
  })

  // Yosan keeps a rate left out, then refuses it on a priced kind (rate_on_a_priced_holding).
  it('clears the old rate when the kind becomes a priced one', () => {
    const dollars = { ...LAND, name: 'Dollars', kind: 'other' as const, purchaseCurrency: 'USD', yearlyRate: '8' }
    const change = checkChange({ ...dollars, kind: 'foreign_currency' }, dollars, 'en').value
    expect(change).toEqual({ kind: 'foreign_currency', custom_kind_id: null, yearly_rate_bps: null })
  })
})
