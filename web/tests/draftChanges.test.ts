// A draft changed before it's saved: every change comes back to be confirmed, and Save
// keeps the draft as shown (draft_changes.py on Yosan's side).
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { Draft } from '@/lib/types'
import DraftCard from '@/components/add/DraftCard.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  postJson: vi.fn(),
  patchJson: vi.fn(),
}))

const DRAFT: Draft = {
  status: 'draft',
  draft_id: 'd1',
  transaction_name: 'kopi',
  amount_minor: 35000,
  currency: 'IDR',
  direction: 'spending',
  category: 'Makan',
  occurred_on: '2026-12-04',
}

beforeEach(() => vi.clearAllMocks())

describe('changing a draft', () => {
  it('changes the category without saving, then saves it as shown', async () => {
    const draft = { ...DRAFT, category_choices: ['Makan', 'Hiburan', 'Lainnya'] }
    vi.mocked(api.patchJson).mockResolvedValue({ ...draft, category: 'Hiburan', is_changed: true })
    vi.mocked(api.postJson).mockResolvedValue({ status: 'saved', transaction_name: 'kopi' })
    const card = mount(DraftCard, { props: { draft, businessId: null } })
    await card.get('[data-test=category]').setValue('Hiburan')
    await flushPromises()
    expect(api.patchJson).toHaveBeenCalledWith('/api/entries/drafts/d1', { category: 'Hiburan', business_id: null })
    expect(api.postJson).not.toHaveBeenCalled()
    expect(card.find('[data-test=changed]').exists()).toBe(true)
    await card.get('[data-test=save]').trigger('click')
    expect(api.postJson).toHaveBeenCalledWith('/api/entries/drafts/d1/confirm', {
      category: undefined,
      business_id: null,
    })
  })

  it('changes its name, day and time without saving, then saves it as shown', async () => {
    const changed = { ...DRAFT, transaction_name: 'doomsday', occurred_time: '19:30', is_changed: true }
    vi.mocked(api.patchJson).mockResolvedValue(changed)
    vi.mocked(api.postJson).mockResolvedValue({ status: 'saved' })
    const card = mount(DraftCard, { props: { draft: { ...DRAFT, occurred_time: '12:00' }, businessId: null } })
    await card
      .findAll('button')
      .find((button) => button.text() === 'Change')!
      .trigger('click')
    await card.get('[data-test=draft-name]').setValue('doomsday')
    await card.get('[data-test=draft-time]').setValue('19:30')
    await card.get('[data-test=draft-edit]').trigger('submit')
    await flushPromises()
    expect(api.patchJson).toHaveBeenCalledWith('/api/entries/drafts/d1', {
      transaction_name: 'doomsday',
      occurred_time: '19:30',
      business_id: null,
    })
    expect(card.text()).toContain('doomsday')
    expect(card.get('[data-test=changed]').text()).toContain('Check it, then save')
    expect(api.postJson).not.toHaveBeenCalled()
    await card.get('[data-test=save]').trigger('click')
    expect(api.postJson).toHaveBeenCalledWith('/api/entries/drafts/d1/confirm', {
      category: undefined,
      business_id: null,
    })
  })
})

describe('spending or income on the card', () => {
  it('flips the draft from its badge, and the card shows what Yosan re-filed', async () => {
    const flipped = { ...DRAFT, direction: 'income', category: 'Pemasukan Lain', is_changed: true }
    vi.mocked(api.patchJson).mockResolvedValue(flipped)
    const card = mount(DraftCard, { props: { draft: DRAFT, businessId: null } })
    const before = card.get('[data-test=direction-switch]').attributes('aria-label')
    await card.get('[data-test=direction-switch]').trigger('click')
    await flushPromises()
    expect(before).toBe('Switch to Income')
    expect(api.patchJson).toHaveBeenCalledWith('/api/entries/drafts/d1', { direction: 'income', business_id: null })
    expect(card.get('[data-test=direction-switch]').text()).toBe('Income')
    expect(card.find('.direction-flip.is-income').exists()).toBe(true)
    expect(api.postJson).not.toHaveBeenCalled()
  })
})
