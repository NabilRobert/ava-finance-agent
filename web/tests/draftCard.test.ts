// The draft card: saved only on Save, dropped with Don't save, a refused rename, and a
// draft handled already elsewhere.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import { i18n } from '@/i18n'
import DraftCard from '@/components/add/DraftCard.vue'
import { afterTheStamp, DRAFT } from './draftFixtures'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  postJson: vi.fn(),
  patchJson: vi.fn(),
  deleteJson: vi.fn(),
}))

beforeEach(() => vi.clearAllMocks())

describe('a draft', () => {
  it('is saved only when Save is pressed', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'saved', transaction_name: 'kopi' })
    const card = mount(DraftCard, { props: { draft: DRAFT, businessId: null } })
    expect(card.text()).toContain('Rp35.000')
    expect(api.postJson).not.toHaveBeenCalled()
    await card.get('[data-test=save]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/entries/drafts/d1/confirm', {
      amount_minor: undefined,
      business_id: null,
    })
    await afterTheStamp()
    expect(card.emitted('saved')).toHaveLength(1)
  })

  it('sends no category when it was left as drafted', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'saved', transaction_name: 'kopi' })
    const draft = { ...DRAFT, category_choices: ['Makan', 'Hiburan'] }
    const card = mount(DraftCard, { props: { draft, businessId: null } })
    await card.get('[data-test=save]').trigger('click')
    const body = vi.mocked(api.postJson).mock.calls[0]?.[1] as Record<string, unknown>
    expect(body.category).toBeUndefined()
  })

  it('with an unclear amount offers each reading, then asks to save the one picked', async () => {
    vi.mocked(api.patchJson).mockResolvedValue({ ...DRAFT, amount_minor: 25000, is_changed: true })
    const unclear = { ...DRAFT, status: 'choose_amount' as const, amount_minor: null, amount_choices: [25, 25000] }
    const card = mount(DraftCard, { props: { draft: unclear, businessId: 'b1' } })
    const choices = card.findAll('button').filter((button) => button.text().startsWith('Rp'))
    expect(choices.map((button) => button.text())).toEqual(['Rp25', 'Rp25.000'])
    await choices[1]?.trigger('click')
    await flushPromises()
    expect(api.patchJson).toHaveBeenCalledWith('/api/entries/drafts/d1', { amount_minor: 25000, business_id: 'b1' })
    expect(api.postJson).not.toHaveBeenCalled()
    expect(card.find('[data-test=save]').exists()).toBe(true)
  })

  it("is dropped with Don't save", async () => {
    vi.mocked(api.deleteJson).mockResolvedValue({ status: 'discarded' })
    const card = mount(DraftCard, { props: { draft: DRAFT, businessId: null } })
    await card.get('[data-test=discard]').trigger('click')
    await flushPromises()
    expect(api.deleteJson).toHaveBeenCalledWith('/api/entries/drafts/d1', { business_id: null })
    expect(card.emitted('closed')).toBeUndefined() // struck through first
    await card.get('[data-test=draft]').trigger('animationend') // then it has lifted off
    expect(card.emitted('closed')).toHaveLength(1)
  })
})

describe('a draft renamed with a card number (bug 124)', () => {
  it('says the number was refused, not that the draft is gone', async () => {
    const refused = new ApiError(422, 'Unprocessable Entity', { status: 'sensitive_number' })
    vi.mocked(api.patchJson).mockRejectedValue(refused)
    const unclear = { ...DRAFT, status: 'choose_amount' as const, amount_minor: null, amount_choices: [25, 25000] }
    const card = mount(DraftCard, { props: { draft: unclear, businessId: null } })
    const choices = card.findAll('button').filter((button) => button.text().startsWith('Rp'))
    await choices[1]?.trigger('click')
    await flushPromises()
    expect(card.text()).toContain(i18n.global.t('add.sensitive'))
  })
})

describe('a draft handled already, on Telegram or in another tab', () => {
  const savedElsewhere = new ApiError(404, 'no such draft', {
    status: 'draft_not_found',
    outcome: 'saved',
    entry: { transaction_name: 'kopi', amount_minor: 35000, currency: 'IDR' },
  })

  it('says it is already saved when saved again', async () => {
    vi.mocked(api.postJson).mockRejectedValue(savedElsewhere)
    const card = mount(DraftCard, { props: { draft: DRAFT, businessId: null } })
    await card.get('[data-test=save]').trigger('click')
    await flushPromises()
    expect(card.get('[data-test=settled]').text()).toBe('Already saved: kopi, Rp35.000.')
    expect(card.find('[data-test=save]').exists()).toBe(false)
  })

  it('says it is already saved, not that it was dropped', async () => {
    vi.mocked(api.deleteJson).mockRejectedValue(savedElsewhere)
    const card = mount(DraftCard, { props: { draft: DRAFT, businessId: null } })
    await card.get('[data-test=discard]').trigger('click')
    await flushPromises()
    expect(card.get('[data-test=settled]').text()).toBe('Already saved: kopi, Rp35.000.')
    expect(card.emitted('closed')).toBeUndefined()
  })

  it('says it was turned down when saved later', async () => {
    const turnedDown = new ApiError(404, 'gone', { status: 'draft_not_found', outcome: 'discarded' })
    vi.mocked(api.postJson).mockRejectedValue(turnedDown)
    const card = mount(DraftCard, { props: { draft: DRAFT, businessId: null } })
    await card.get('[data-test=save]').trigger('click')
    await flushPromises()
    expect(card.get('[data-test=settled]').text()).toBe('That draft was already turned down, so nothing was saved.')
  })
})
