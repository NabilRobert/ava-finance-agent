import { flushPromises, mount } from '@vue/test-utils'
import { Lock } from 'lucide-vue-next'
import { beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import AddEntry from '@/components/add/AddEntry.vue'
import EntryForm from '@/components/add/EntryForm.vue'
import DeleteMyData from '@/components/account/DeleteMyData.vue'
import AccountPage from '@/pages/AccountPage.vue'
import AddPage from '@/pages/AddPage.vue'
import AskPage from '@/pages/AskPage.vue'
import ChatTurn from '@/components/ask/ChatTurn.vue'
import DraftCard from '@/components/add/DraftCard.vue'
import DrawerHead from '@/components/ui/DrawerHead.vue'
import type { ChatTurn as ChatTurnData } from '@/lib/chat'
import { newTurn } from '@/lib/chatThread'
import { i18n } from '@/i18n'
import { session } from '@/lib/session'
import { afterTheStamp, DRAFT } from './draftFixtures'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
  patchJson: vi.fn(),
  deleteJson: vi.fn(),
  postForm: vi.fn(),
}))

beforeEach(() => vi.clearAllMocks())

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

  it("shows the lock line when the form's name carries a card number", async () => {
    const refused = new ApiError(422, 'Unprocessable Entity', { status: 'sensitive_number' })
    vi.mocked(api.postJson).mockRejectedValue(refused)
    const page = mount(AddEntry, { props: { businessId: null } })
    const form = page.findComponent(EntryForm)
    await form.findAll('input')[0]!.setValue('kartu 4111111111111111')
    await form.findAll('input')[1]!.setValue('35000')
    await form.get('form').trigger('submit')
    await flushPromises()
    const note = page.get('[data-test=note]')
    expect(note.text()).toContain('card or account number')
    expect(note.findComponent(Lock).exists()).toBe(true)
    expect(page.emitted('draft')).toBeUndefined()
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

  async function openedQuestion() {
    const card = mount(DeleteMyData, IN_PLACE)
    await card.get('[data-test=delete-my-data]').trigger('click')
    await vi.dynamicImportSettled()
    return card
  }

  it.each([
    ['id', 'Catatan pembayaran paketmu tetap disimpan 10 tahun'],
    ['en', 'The record of your plan payments stays for 10 years'],
    ['ja', '帳簿のため10年間保管します'],
  ] as const)('says that the record of a payment stays, only to someone who paid (%s)', async (language, stays) => {
    i18n.global.locale.value = language
    onTestFinished(() => void (i18n.global.locale.value = 'en'))
    for (const hasPaid of [true, false]) {
      vi.mocked(api.getJson).mockResolvedValue({ delete_after: null, keeps_payment_records: hasPaid })
      const card = await openedQuestion()
      await flushPromises()
      expect(card.text().includes(stays)).toBe(hasPaid)
      card.unmount()
    }
    expect(api.getJson).toHaveBeenCalledWith('/api/deletion')
  })

  it('waits for that answer before it lets them confirm, and never blocks on a failed one', async () => {
    let fail: (reason: Error) => void = () => undefined
    vi.mocked(api.getJson).mockReturnValue(new Promise((_, reject) => (fail = reject)))
    const card = await openedQuestion()
    expect(card.get('[data-test=confirm-delete]').attributes('disabled')).toBeDefined()
    fail(new Error('offline'))
    await flushPromises()
    expect(card.get('[data-test=confirm-delete]').attributes('disabled')).toBeUndefined()
    expect(card.find('[data-test=payments-stay]').exists()).toBe(false)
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
