import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import { createMemoryHistory } from 'vue-router'
import AddEntry from '@/components/AddEntry.vue'
import SignIn from '@/components/SignIn.vue'
import { createAvaRouter } from '@/router'
import DeleteMyData from '@/components/account/DeleteMyData.vue'
import AccountPage from '@/pages/AccountPage.vue'
import AddPage from '@/pages/AddPage.vue'
import AskPage from '@/pages/AskPage.vue'
import ChatTurn from '@/components/ask/ChatTurn.vue'
import DraftCard from '@/components/DraftCard.vue'
import DrawerHead from '@/components/DrawerHead.vue'
import type { ChatTurn as ChatTurnData } from '@/lib/chat'
import { newTurn } from '@/lib/chatThread'
import { session } from '@/lib/session'
import type { Draft } from '@/lib/types'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
  patchJson: vi.fn(),
  deleteJson: vi.fn(),
  postForm: vi.fn(),
  previewLink: vi.fn(),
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

// Save shows its stamp before the card moves on, so a saved draft is reported a beat later.
const afterTheStamp = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 300))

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

describe('adding an entry', () => {
  it('passes on the draft Yosan read from a message', async () => {
    vi.mocked(api.postJson).mockResolvedValue(DRAFT)
    const form = mount(AddEntry, { props: { businessId: null } })
    await form.get('#entry-text').setValue('kopi 35rb')
    await form.get('form').trigger('submit')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/entries/drafts', { text: 'kopi 35rb', business_id: null })
    expect(form.emitted('draft')).toEqual([[DRAFT, 'kopi 35rb', '']])
  })

  it('explains why a card number was not saved', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'sensitive_number' })
    const form = mount(AddEntry, { props: { businessId: null } })
    await form.get('#entry-text').setValue('bayar 4111 1111 1111 1111')
    await form.get('form').trigger('submit')
    await flushPromises()
    expect(form.get('[data-test=note]').text()).toContain('card or account number')
    expect(form.emitted('draft')).toBeUndefined()
  })
})

describe('a sign-in link from the bot', () => {
  it('offers its button, says whose it is, and takes the token off the address bar', async () => {
    vi.mocked(api.previewLink).mockResolvedValue({ display_name: 'Rina Wulandari', username: 'rinawu' })
    const router = createAvaRouter(createMemoryHistory())
    await router.push('/#signin=abcDEF123_-abcDEF123_-abcDEF12')
    const page = mount(SignIn, { props: { botId: '42', botUsername: 'ava_bot' }, global: { plugins: [router] } })
    await flushPromises()
    expect(page.text()).toContain('Sign in to Yosan')
    expect(page.get('[data-test=link-person]').text()).toContain('Signing in asRina Wulandari@rinawu')
    expect(router.currentRoute.value.hash).toBe('')
  })

  it('says at once when the link is already used', async () => {
    vi.mocked(api.previewLink).mockRejectedValue(new api.ApiError(410, 'gone'))
    const router = createAvaRouter(createMemoryHistory())
    await router.push('/#signin=abcDEF123_-abcDEF123_-abcDEF12')
    const page = mount(SignIn, { props: { botId: '42', botUsername: 'ava_bot' }, global: { plugins: [router] } })
    await flushPromises()
    expect(page.text()).not.toContain('Sign in to Yosan')
    expect(page.find('[data-test=link-person]').exists()).toBe(false)
  })
})

describe('the Add page', () => {
  it('attaches a receipt picked before saving to the saved entry', async () => {
    const saved = { ...DRAFT, entry_id: 'e1', status: 'saved' }
    vi.mocked(api.postJson).mockResolvedValue(saved)
    vi.mocked(api.postForm).mockResolvedValue({ status: 'attached' })
    const page = mount(AddPage, { global: { stubs: { RouterLink: true } } })
    const receipts = ['struk.jpg', 'struk-2.jpg'].map((name) => new File(['receipt'], name, { type: 'image/jpeg' }))
    page.findComponent(AddEntry).vm.$emit('update:files', receipts)
    page.findComponent(AddEntry).vm.$emit('draft', DRAFT)
    await flushPromises()
    await page.get('[data-test=save]').trigger('click')
    await afterTheStamp()
    await flushPromises()
    const form = vi.mocked(api.postForm).mock.calls[0]?.[1] as FormData
    expect(JSON.parse(String(form.get('entry')))).toMatchObject({ entry_id: 'e1' })
    expect((form.get('file') as File).name).toBe('struk.jpg')
    const second = vi.mocked(api.postForm).mock.calls[1]?.[1] as FormData
    expect((second.get('file') as File).name).toBe('struk-2.jpg')
    expect(page.get('[data-test=just-saved]').text()).toContain('kopi')
  })

  it('shows where the draft will go and the latest entries before anything is written', async () => {
    const earlier = { ...DRAFT, entry_id: 'e0', transaction_name: 'Listrik', direction: 'spending' as const }
    vi.mocked(api.getJson).mockResolvedValue({ entries: [earlier], totals_minor_units: {}, is_truncated: false })
    const page = mount(AddPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(page.find('[data-test=draft-empty]').exists()).toBe(true)
    expect(page.get('[data-test=just-saved]').text()).toContain('Listrik')
  })
})

describe('while waiting', () => {
  it('a draft says it is saving until Yosan answers', async () => {
    vi.mocked(api.postJson).mockReturnValue(new Promise(() => {}))
    const card = mount(DraftCard, { props: { draft: DRAFT, businessId: null } })
    await card.get('[data-test=save]').trigger('click')
    expect(card.get('[data-test=save]').text()).toBe('Saving…')
    expect(card.get('[data-test=save]').attributes('disabled')).toBeDefined()
  })

  it('Ask shows Yosan reading before the first word arrives', () => {
    const turn: ChatTurnData = newTurn(1, 'kopi bulan ini?', [])
    const props = { turn, businessId: null }
    expect(mount(ChatTurn, { props: { ...props, waiting: true } }).text()).toContain('Reading your entries…')
    expect(mount(ChatTurn, { props: { ...props, waiting: false } }).text()).not.toContain('Reading your entries…')
  })
})

describe("a question Ask couldn't answer", () => {
  function failed(fields: Partial<ChatTurnData> = {}) {
    const turn: ChatTurnData = { ...newTurn(1, 'sisa uangku berapa?', []), problem: 'Yosan is unreachable.', ...fields }
    return mount(ChatTurn, { props: { turn, businessId: null } })
  }

  it('says why on the alert card and offers to try again', async () => {
    const shown = failed()
    expect(shown.get('[data-test=turn-problem]').text()).toContain('Yosan is unreachable.')
    await shown.get('[data-test=turn-retry]').trigger('click')
    expect(shown.emitted('retry')).toHaveLength(1)
  })

  it('offers no retry once the entry was saved and only its receipt failed', () => {
    expect(failed({ savedName: 'kopi' }).find('[data-test=turn-retry]').exists()).toBe(false)
  })
})

describe('Ask', () => {
  it("shows the thread kept by Yosan, with Telegram's messages and Riwayat by day", async () => {
    const at = new Date().toISOString()
    const base = { request_id: null, draft_id: null, outcome: null, entry_id: null, receipts: [] }
    vi.mocked(api.getJson).mockResolvedValue({
      messages: [
        {
          ...base,
          message_id: 'm1',
          kind: 'question',
          channel: 'telegram',
          created_at: at,
          text: 'kopi?',
          answer: 'Rp57.000.',
        },
        { ...base, message_id: 'm2', kind: 'topic', channel: 'web', created_at: at },
      ],
    })
    const page = mount(AskPage, { attachTo: document.body, global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(api.getJson).toHaveBeenCalledWith('/api/chat', { business_id: null, after: null })
    expect(page.text()).toContain('via Telegram')
    expect(page.text()).toContain('New topic · Yosan starts afresh')
    expect(page.get('aside').text()).toContain('Today')
    expect(page.get('aside').text()).toContain('kopi?')
    expect(page.get('[data-test=no-secrets]').text()).toContain(
      "Don't send PINs, passwords, OTP codes or card numbers.",
    )
    expect(page.get('[data-test=no-secrets] router-link-stub').attributes('to')).toBe('/terms')
    page.unmount()
  })
})

describe('deleting my data', () => {
  // The question opens in a panel teleported to the page's body; here it stays in place.
  const IN_PLACE = { global: { stubs: { teleport: true, RouterLink: true } } }

  beforeEach(() => {
    session.me = { signed_in: true, bot_username: null, bot_id: null, delete_after: null }
  })

  it('asks in a dialog first and sends nothing until confirmed', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ delete_after: '2026-12-08T05:00:00Z' })
    const card = mount(DeleteMyData, IN_PLACE)
    await card.get('[data-test=delete-my-data]').trigger('click')
    await vi.dynamicImportSettled() // the dialog loads when first opened
    await flushPromises()
    expect(api.postJson).not.toHaveBeenCalled()
    expect(card.text()).toContain('Delete your data?')
    await card.get('[data-test=confirm-delete]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/deletion')
    expect(session.me?.delete_after).toBe('2026-12-08T05:00:00Z')
    expect(card.find('[data-test=deletion-pending]').text()).toContain('08/12/26')
  })

  it('undoes a pending deletion and says the data stays', async () => {
    session.me!.delete_after = '2026-12-08T05:00:00Z'
    vi.mocked(api.deleteJson).mockResolvedValue({ status: 'cancelled' })
    const card = mount(DeleteMyData, IN_PLACE)
    await card.get('[data-test=undo-deletion]').trigger('click')
    await flushPromises()
    expect(api.deleteJson).toHaveBeenCalledWith('/api/deletion')
    expect(card.get('[data-test=status-toast]').text()).toBe('Undone: your data stays.')
  })
})

describe("a drawer's head", () => {
  it('shows its kicker over its title, the line under it, and asks to close', async () => {
    const props = { kicker: 'Holding · Gold', title: 'Gold bar' }
    const head = mount(DrawerHead, { props, slots: { default: 'Added 15 Mar 2026' } })
    expect(head.get('h2').text()).toBe('Gold bar')
    expect(head.text()).toContain('Holding · Gold')
    expect(head.text()).toContain('Added 15 Mar 2026')
    await head.get('button[aria-label=Close]').trigger('click')
    expect(head.emitted('close')).toHaveLength(1)
  })
})

describe('the Account page', () => {
  it('offers everything the person keeps as one download', () => {
    const page = mount(AccountPage)
    const link = page.get('[data-test=export-row] a')
    expect(link.attributes('href')).toBe('/api/export')
    expect(link.attributes('download')).toBeDefined()
  })
})
