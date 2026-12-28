// The check before a proof is sent (D135): nothing leaves before "Ya, kirim"; Ganti file and
// Batal change or drop the pick; a failed send offers Kirim lagi without asking again; a PDF
// shows its name, size and a link; a photo the browser can't draw shows its name; a file over
// the limit is refused before the question; the preview's URL is freed.
import { mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ProofUpload from '@/components/plan/ProofUpload.vue'
import { MAX_RECEIPT_PDF_BYTES } from '@/lib/receipts'

const FOR_WHAT = 'For Rp120.000, 3 months.'
const PHOTO = new File(['slip'], 'bukti.jpg', { type: 'image/jpeg' })
const OTHER_PHOTO = new File(['slip 2'], 'bukti-2.jpg', { type: 'image/jpeg' })
const PDF = new File(['%PDF'], 'bukti.pdf', { type: 'application/pdf' })

const createObjectURL = vi.fn((file: Blob) => `blob:${(file as File).name}`)
const revokeObjectURL = vi.fn()

beforeEach(() => {
  Object.assign(URL, { createObjectURL, revokeObjectURL })
})
afterEach(() => vi.clearAllMocks())

function upload(props: Partial<{ busy: boolean; problem: string; canRetry: boolean }> = {}) {
  return mount(ProofUpload, {
    props: { busy: false, problem: '', canRetry: false, label: 'Upload the receipt', forWhat: FOR_WHAT, ...props },
    attachTo: document.body,
  })
}

async function pick(wrapper: VueWrapper, file: File, where = 'proof-pick'): Promise<void> {
  const input = wrapper.get(`[data-test=${where}] input`)
  Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
  await input.trigger('change')
}

describe('a picked proof', () => {
  it('is shown and asked about, and sent only after Ya, kirim', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    expect(wrapper.emitted('send')).toBeUndefined()
    expect(wrapper.get('[data-test=proof-check-photo]').attributes('src')).toBe('blob:bukti.jpg')
    expect(wrapper.text()).toContain('Is this the right transfer proof?')
    expect(wrapper.text()).toContain(FOR_WHAT)
    await wrapper.get('[data-test=proof-send]').trigger('click')
    expect(wrapper.emitted('send')).toEqual([[PHOTO]])
  })

  it('moves focus to the question', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    expect(document.activeElement).toBe(wrapper.get('[data-test=proof-check-question]').element)
    wrapper.unmount()
  })

  it('takes another file with Ganti file, freeing the first one’s preview', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    await pick(wrapper, OTHER_PHOTO, 'proof-change')
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:bukti.jpg')
    await wrapper.get('[data-test=proof-send]').trigger('click')
    expect(wrapper.emitted('send')).toEqual([[OTHER_PHOTO]])
  })

  it('goes back with Batal, sending nothing', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    await wrapper.get('[data-test=proof-cancel]').trigger('click')
    expect(wrapper.find('[data-test=proof-check]').exists()).toBe(false)
    expect(wrapper.find('[data-test=proof-pick]').exists()).toBe(true)
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:bukti.jpg')
    expect(wrapper.emitted('send')).toBeUndefined()
  })

  it('keeps every button off while it sends, so it goes once', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    await wrapper.setProps({ busy: true })
    expect(wrapper.get('[data-test=proof-send]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-test=proof-cancel]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-test=proof-change]').exists()).toBe(false)
  })

  it('stays on screen after a failed send, and Kirim lagi sends it again without asking', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    await wrapper.get('[data-test=proof-send]').trigger('click')
    await wrapper.setProps({ busy: true })
    await wrapper.setProps({ busy: false, canRetry: true, problem: 'The receipt wasn’t sent.' })
    expect(wrapper.find('[data-test=proof-check-photo]').exists()).toBe(true)
    await wrapper.get('[data-test=proof-retry]').trigger('click')
    expect(wrapper.emitted('send')).toEqual([[PHOTO], [PHOTO]])
  })

  it('after a failed send, sends the file picked with Ganti file, asked about anew', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    await wrapper.get('[data-test=proof-send]').trigger('click')
    await wrapper.setProps({ busy: true })
    await wrapper.setProps({ busy: false, canRetry: true, problem: 'The receipt wasn’t sent.' })
    await pick(wrapper, OTHER_PHOTO, 'proof-change')
    expect(wrapper.find('[data-test=proof-retry]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('The receipt wasn’t sent.')
    await wrapper.get('[data-test=proof-send]').trigger('click')
    expect(wrapper.emitted('send')).toEqual([[PHOTO], [OTHER_PHOTO]])
  })

  it('closes and frees its preview once a send went through', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    await wrapper.setProps({ busy: true })
    await wrapper.setProps({ busy: false })
    expect(wrapper.find('[data-test=proof-check]').exists()).toBe(false)
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:bukti.jpg')
  })
})

describe('a proof that isn’t a photo to show', () => {
  it('shows a PDF’s name and size, with a link that opens it', async () => {
    const wrapper = upload()
    await pick(wrapper, PDF)
    expect(wrapper.find('[data-test=proof-check-photo]').exists()).toBe(false)
    expect(wrapper.get('[data-test=proof-check-file]').text()).toContain('bukti.pdf')
    expect(wrapper.get('[data-test=proof-check-file]').text()).toContain('1 KB')
    const open = wrapper.get('[data-test=proof-check-open]')
    expect([open.attributes('href'), open.attributes('target')]).toEqual(['blob:bukti.pdf', '_blank'])
  })

  it('falls back to the name of a photo the browser can’t draw, never a broken picture', async () => {
    const wrapper = upload()
    await pick(wrapper, new File(['heic'], 'slip.heic', { type: 'image/heic' }))
    await wrapper.get('[data-test=proof-check-photo]').trigger('error')
    expect(wrapper.find('[data-test=proof-check-photo]').exists()).toBe(false)
    expect(wrapper.get('[data-test=proof-check-file]').text()).toContain('slip.heic')
    expect(wrapper.text()).toContain('can’t be shown here')
  })

  it('refuses a file over the limit before any question', async () => {
    const wrapper = upload()
    await pick(wrapper, new File([new Uint8Array(MAX_RECEIPT_PDF_BYTES + 1)], 'big.pdf', { type: 'application/pdf' }))
    expect(wrapper.find('[data-test=proof-check]').exists()).toBe(false)
    expect(createObjectURL).not.toHaveBeenCalled()
  })
})

describe('leaving the page', () => {
  it('frees the preview', async () => {
    const wrapper = upload()
    await pick(wrapper, PHOTO)
    wrapper.unmount()
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:bukti.jpg')
  })
})
