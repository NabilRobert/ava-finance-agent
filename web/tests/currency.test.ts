// Yen beside rupiah on the web (D39): written right, read right, never added together.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { totalsByCategory } from '@/lib/categories'
import { seriesFor } from '@/lib/chart'
import { currenciesIn, shownCurrency } from '@/lib/currency'
import { amountFromInput, formatCompact, formatMoney, yenFromInput } from '@/lib/money'
import { session } from '@/lib/session'
import type { Draft, Entry, MonthTotal } from '@/lib/types'
import CurrencySwitch from '@/components/CurrencySwitch.vue'
import DraftCard from '@/components/DraftCard.vue'
import EntryForm from '@/components/add/EntryForm.vue'
import AccountPage from '@/pages/AccountPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  postJson: vi.fn(),
}))

const YEN_DRAFT: Draft = {
  status: 'draft',
  draft_id: 'd1',
  transaction_name: 'ramen',
  amount_minor: 1200,
  currency: 'JPY',
  direction: 'spending',
  category: 'Makan',
  occurred_on: '2026-12-04',
}

function entry(amount: number, currency: string): Entry {
  return {
    entry_id: `${currency}-${amount}`,
    transaction_name: 'x',
    amount_minor: amount,
    currency,
    occurred_on: '2026-12-01',
    direction: 'spending',
    category: 'Makan',
  }
}

function signedIn(homeCurrency: 'IDR' | 'JPY'): void {
  session.me = { signed_in: true, status: 'approved', home_currency: homeCurrency, bot_username: null, bot_id: null }
}

beforeEach(() => {
  vi.clearAllMocks()
  session.businessId = null
  session.currency = null
  signedIn('IDR')
})

describe('money in yen', () => {
  it('writes yen with a yen sign and commas', () => {
    expect(formatMoney(1_200_000, 'JPY')).toBe('¥1,200,000')
  })

  it('never shortens yen into rupiah words', () => {
    expect(formatCompact(4_250_000, 'JPY')).toBe('¥4,250,000')
  })

  it('reads typed yen with or without the sign and commas', () => {
    expect(yenFromInput('¥ 1,200')).toBe(1200)
    expect(yenFromInput('1200')).toBe(1200)
    expect(yenFromInput('12rb')).toBeNull()
  })

  it('reads typed amounts in the currency asked for', () => {
    expect(amountFromInput('1.500', 'IDR')).toBe(1500)
    expect(amountFromInput('1,500', 'JPY')).toBe(1500)
  })
})

describe('totals in one currency', () => {
  it('a month series counts only the currency asked for', () => {
    const totals: MonthTotal[] = [
      { month: '2026-12', direction: 'spending', currency: 'JPY', total_minor: 1_200 },
      { month: '2026-12', direction: 'spending', currency: 'IDR', total_minor: 50_000 },
    ]
    expect(seriesFor(totals, ['2026-12'], 'spending', 'JPY')).toEqual([1_200])
  })

  it('category totals count only the currency asked for', () => {
    const totals = totalsByCategory([entry(50_000, 'IDR'), entry(1_200, 'JPY')], 'spending', 'JPY')
    expect(totals.get('Makan')).toBe(1_200)
  })

  it('finds which currencies the totals hold', () => {
    expect(currenciesIn({ spending: { JPY: 1, IDR: 2 } })).toEqual(['IDR', 'JPY'])
  })
})

describe('which currency a page shows', () => {
  it('starts on the home currency when there are both', () => {
    signedIn('JPY')
    expect(shownCurrency(['IDR', 'JPY'])).toBe('JPY')
  })

  it('follows the pick on the switch', () => {
    session.currency = 'IDR'
    signedIn('JPY')
    expect(shownCurrency(['IDR', 'JPY'])).toBe('IDR')
  })

  it('shows the only currency there is, whatever the home', () => {
    expect(shownCurrency(['JPY'])).toBe('JPY')
  })

  it('is always rupiah in a business', () => {
    session.businessId = 'b1'
    signedIn('JPY')
    expect(shownCurrency(['IDR', 'JPY'])).toBe('IDR')
  })
})

describe('the Rp / ¥ switch', () => {
  it('is hidden with one currency', () => {
    expect(
      mount(CurrencySwitch, { props: { available: ['IDR'] } })
        .find('[role=radiogroup]')
        .exists(),
    ).toBe(false)
  })

  it('appears with both, and a tap picks the currency', async () => {
    const control = mount(CurrencySwitch, { props: { available: ['IDR', 'JPY'] } })
    await control.findAll('[role=radio]')[1]!.trigger('click')
    expect(session.currency).toBe('JPY')
  })
})

describe('a yen draft', () => {
  it('shows its amount in yen', () => {
    expect(mount(DraftCard, { props: { draft: YEN_DRAFT, businessId: null } }).text()).toContain('¥1,200')
  })

  it('says when rupiah was only implied', () => {
    const draft: Draft = { ...YEN_DRAFT, currency: 'IDR', amount_minor: 25_000, confirm_currency: true }
    const card = mount(DraftCard, { props: { draft, businessId: null } })
    expect(card.get('[data-test=implied-rupiah]').text()).toContain('Read as rupiah')
  })

  it('reads a corrected amount in yen', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'saved', transaction_name: 'ramen' })
    const card = mount(DraftCard, { props: { draft: YEN_DRAFT, businessId: null } })
    const changeAmount = card.findAll('button').find((button) => button.text().includes('amount'))!
    await changeAmount.trigger('click')
    await card.get('[data-test=corrected-amount]').setValue('1,500')
    await card.get('form').trigger('submit')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/entries/drafts/d1/confirm', {
      amount_minor: 1500,
      category: undefined,
      business_id: null,
    })
  })
})

describe('the entry form', () => {
  async function submit(form: ReturnType<typeof mount>): Promise<void> {
    await form.findAll('input')[0]!.setValue('Sewa')
    await form.findAll('input')[1]!.setValue('1,200')
    await form.get('form').trigger('submit')
    await flushPromises()
  }

  it('starts on the home currency and sends it', async () => {
    signedIn('JPY')
    vi.mocked(api.postJson).mockResolvedValue(YEN_DRAFT)
    const form = mount(EntryForm, { props: { businessId: null } })
    await submit(form)
    expect(vi.mocked(api.postJson).mock.calls[0]![1]).toMatchObject({ amount_minor: 1200, currency: 'JPY' })
  })

  it('offers no yen in a business', () => {
    signedIn('JPY')
    const form = mount(EntryForm, { props: { businessId: 'b1' } })
    expect(form.find('[data-test=currency]').exists()).toBe(false)
  })
})

describe('the home currency on the Account page', () => {
  it('warns that past entries keep their currency', () => {
    const row = mount(AccountPage).get('[data-test=home-currency-row]')
    expect(row.text()).toContain('past entries keep their currency')
  })

  it('changes it and remembers the answer', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ home_currency: 'JPY' })
    const page = mount(AccountPage)
    const yen = page.get('[data-test=home-currency-row]').findAll('[role=radio]')[1]!
    await yen.trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/home-currency', { home_currency: 'JPY' })
    expect(session.me?.home_currency).toBe('JPY')
  })
})
