import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { receiptFailureMessage } from '@/lib/failure'
import {
  MAX_RECEIPT_BYTES,
  MAX_RECEIPT_PDF_BYTES,
  fileSize,
  receiptLimits,
  receiptUrl,
  withinLimits,
} from '@/lib/receipts'
import type { Entry, Receipt } from '@/lib/types'
import CategoryMenu from '@/components/entries/CategoryMenu.vue'
import EntryDrawer from '@/components/entries/EntryDrawer.vue'
import ReceiptViewer from '@/components/receipts/ReceiptViewer.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  patchJson: vi.fn(),
  deleteJson: vi.fn(),
  postForm: vi.fn(),
}))

const PHOTO: Receipt = {
  attachment_id: 'a1',
  entry_id: 'e1',
  media_type: 'image/webp',
  size_bytes: 1_258_291,
  created_at: '2026-12-03T09:14:00Z',
}
const ENTRY: Entry = {
  entry_id: 'e1',
  transaction_name: 'Gojek',
  amount_minor: 25000,
  currency: 'IDR',
  occurred_on: '2026-12-03',
  direction: 'spending',
  category: null,
  receipts: [PHOTO],
}
const TELEPORTED = { global: { stubs: { teleport: true } } }

beforeEach(() => vi.clearAllMocks())

describe('moving an entry to another category', () => {
  it('saves the pick at once and remembers the words unless told not to', async () => {
    vi.mocked(api.patchJson).mockResolvedValue({ entry: { ...ENTRY, category: 'Transport' } })
    const menu = mount(CategoryMenu, { props: { entry: ENTRY, businessId: null } })
    expect(menu.text()).toContain('Remember for “gojek”')
    await menu.findAll('[role=menuitemradio]')[1]?.trigger('click')
    await flushPromises()
    expect(api.patchJson).toHaveBeenCalledWith('/api/entries/e1', {
      category: 'Transport',
      remember_category: true,
      business_id: null,
    })
    expect(menu.emitted('changed')?.[0]).toEqual([{ ...ENTRY, category: 'Transport' }])
  })

  it('does not remember when the switch is off', async () => {
    vi.mocked(api.patchJson).mockResolvedValue({ entry: ENTRY })
    const menu = mount(CategoryMenu, { props: { entry: ENTRY, businessId: 'b1' } })
    await menu.get('[role=switch]').trigger('click')
    await menu.findAll('[role=menuitemradio]')[0]?.trigger('click')
    expect(api.patchJson).toHaveBeenCalledWith('/api/entries/e1', {
      category: 'Makan',
      remember_category: false,
      business_id: 'b1',
    })
  })
})

describe('the edit drawer', () => {
  it('says when the entry was saved and when it was edited', () => {
    const timed = { ...ENTRY, saved_at: '2026-12-03T07:32:00+00:00', edited_at: '2026-12-04T02:10:00+00:00' }
    const drawer = mount(EntryDrawer, { props: { entry: timed, businessId: null }, ...TELEPORTED })
    const times = drawer.get('[data-test=entry-times]').text()
    expect(times).toMatch(/^Saved .+ · Edited .+$/)
  })

  it('says nothing about times for an entry kept before they were', () => {
    const drawer = mount(EntryDrawer, { props: { entry: ENTRY, businessId: null }, ...TELEPORTED })
    expect(drawer.find('[data-test=entry-times]').exists()).toBe(false)
  })

  it('sends the changed name and amount', async () => {
    vi.mocked(api.patchJson).mockResolvedValue({ entry: ENTRY })
    const drawer = mount(EntryDrawer, { props: { entry: ENTRY, businessId: null }, ...TELEPORTED })
    await drawer.get('[data-test=edit-name]').setValue('Gojek ke kantor')
    await drawer.get('[data-test=edit-amount]').setValue('27.500')
    await drawer.get('form').trigger('submit')
    await flushPromises()
    expect(api.patchJson).toHaveBeenCalledWith('/api/entries/e1', {
      transaction_name: 'Gojek ke kantor',
      amount_minor: 27500,
      occurred_on: '2026-12-03',
      direction: 'spending',
      business_id: null,
    })
    expect(drawer.emitted('changed')).toHaveLength(1)
  })

  it('deletes only after the second, explicit yes', async () => {
    vi.mocked(api.deleteJson).mockResolvedValue({ status: 'deleted' })
    const drawer = mount(EntryDrawer, { props: { entry: ENTRY, businessId: null }, ...TELEPORTED })
    await drawer.get('[data-test=delete-entry]').trigger('click')
    expect(api.deleteJson).not.toHaveBeenCalled()
    await drawer.get('[data-test=confirm-box] [data-test=confirm]').trigger('click')
    await flushPromises()
    expect(api.deleteJson).toHaveBeenCalledWith('/api/entries/e1', { business_id: null })
    expect(drawer.emitted('deleted')).toHaveLength(1)
  })
})

describe('the receipt viewer', () => {
  it('shows a photo from its own address and downloads it by the entry’s date', () => {
    const viewer = mount(ReceiptViewer, { props: { entry: ENTRY, businessId: 'b1' }, ...TELEPORTED })
    expect(viewer.get('[data-test=receipt-photo]').attributes('src')).toBe('/api/attachments/a1?business_id=b1')
    expect(viewer.get('[data-test=download]').attributes('download')).toBe('struk-2026-12-03.webp')
    expect(viewer.text()).toContain('Only this business’s members can see this.')
  })

  it('never draws a PDF in the page', () => {
    const pdf = { ...PHOTO, media_type: 'application/pdf' }
    const viewer = mount(ReceiptViewer, {
      props: { entry: { ...ENTRY, receipts: [pdf] }, businessId: null },
      ...TELEPORTED,
    })
    expect(viewer.find('[data-test=receipt-photo]').exists()).toBe(false)
    expect(viewer.text()).toContain('A PDF opens through Download')
  })

  it('deletes a receipt only after the second, explicit yes', async () => {
    vi.mocked(api.deleteJson).mockResolvedValue({ status: 'deleted' })
    const viewer = mount(ReceiptViewer, { props: { entry: ENTRY, businessId: null }, ...TELEPORTED })
    await viewer.get('[data-test=delete-receipt]').trigger('click')
    expect(api.deleteJson).not.toHaveBeenCalled()
    await viewer.get('[data-test=confirm-box] [data-test=confirm]').trigger('click')
    await flushPromises()
    expect(api.deleteJson).toHaveBeenCalledWith('/api/attachments/a1', { business_id: null })
    expect(viewer.emitted('changed')).toHaveLength(1)
  })
})

describe('how a receipt reads', () => {
  it('gives its size the way people say it', () => {
    expect(fileSize(1_258_291, 'id')).toBe('1,2 MB')
    expect(fileSize(880_640, 'en')).toBe('860 KB')
  })

  it('asks for a download only when told to', () => {
    expect(receiptUrl(PHOTO, null)).toBe('/api/attachments/a1')
    expect(receiptUrl(PHOTO, null, true)).toBe('/api/attachments/a1?download=true')
  })
})

describe('how many receipts an entry takes', () => {
  const file = (name: string, size = 1000, type = 'image/jpeg'): File =>
    new File([new Uint8Array(size)], name, { type })

  it('keeps up to five in all, counting the ones already kept', () => {
    const picked = ['a', 'b', 'c'].map((name) => file(name))
    expect(withinLimits(picked, 3)).toEqual({ files: picked.slice(0, 2), problem: 'receipt.tooMany' })
    expect(withinLimits(picked, 0)).toEqual({ files: picked, problem: '' })
  })

  it('leaves out a file over 10 MB and says so', () => {
    const small = file('small')
    const kept = withinLimits([file('big', MAX_RECEIPT_BYTES + 1), small], 0)
    expect(kept).toEqual({ files: [small], problem: 'receipt.tooBig' })
  })

  it('leaves out a PDF over 2 MB but keeps a photo of the same size', () => {
    const size = MAX_RECEIPT_PDF_BYTES + 1
    const photo = file('photo', size)
    const kept = withinLimits([file('pdf', size, 'application/pdf'), photo], 0)
    expect(kept).toEqual({ files: [photo], problem: 'receipt.tooBig' })
  })

  it('says the limits as the messages show them', () => {
    expect(receiptLimits('en')).toEqual({ photo: '10 MB', pdf: '2 MB' })
  })
})

describe('receiptFailureMessage', () => {
  it('words the day’s quota as tomorrow, not as a burst', () => {
    expect(receiptFailureMessage(new api.ApiError(429, 'rate_limited'))).toMatch(/tomorrow/)
  })

  it('words the disk floor as the server, not as the file', () => {
    const said = receiptFailureMessage(new api.ApiError(503, 'overloaded'))
    expect(said).toMatch(/can’t be kept right now/)
    expect(said).not.toMatch(/only photos or PDFs/)
  })

  it('leaves every other refusal to failureMessage', () => {
    expect(receiptFailureMessage(new api.ApiError(415, 'unsupported_file_type'))).toMatch(/only photos or PDFs/)
  })
})
