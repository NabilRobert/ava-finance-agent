// The admin's Pengumuman (D142): the text fallback a reader gets (ja → en → id, en → id); the
// form's checks (Indonesian required, the 80 and 600 limits, maintenance's end time) and the
// body Save sends; the preview's where-it-goes, its language sentences and its can't-take-back
// line; Terbitkan sending the preview's updated_at, and a draft edited since reloading the
// preview with the reason; Hapus and Turunkan asking first. Made-up texts only.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import {
  MAX_BODY_CHARS,
  MAX_TITLE_CHARS,
  momentFromInput,
  textFor,
  type Announcement,
  type AnnouncementKind,
  type AnnouncementPreview,
  type AnnouncementTexts,
} from '@/lib/announcements'
import { listedFor, MORE, SIDEBAR, type Viewer } from '@/lib/pages'
import AnnouncementForm from '@/components/announcements/AnnouncementForm.vue'
import AnnouncementPreviewView from '@/components/announcements/AnnouncementPreview.vue'
import AnnouncementsPage from '@/pages/AnnouncementsPage.vue'

const CONFLICT = 409
const ID_TEXT = { title: 'Fitur baru untuk Rina Contoh', body: 'Sekarang bisa mencatat lewat foto.' }
const EN_TEXT = { title: 'Something new', body: 'You can now record with a photo.' }
const JA_TEXT = { title: '新機能', body: '写真で記録できます。' }

function announcementWith(changes: Partial<Announcement> = {}): Announcement {
  return {
    announcement_id: 'a1',
    kind: 'big',
    texts: { id: ID_TEXT, en: null, ja: null },
    ends_at: null,
    created_at: '2026-12-28T02:00:00Z',
    updated_at: '2026-12-28T02:05:00Z',
    published_at: null,
    taken_down_at: null,
    state: 'draft',
    told: { telegram: { sent: 0, gone: 0, waiting: 0 }, whatsapp: { sent: 0, waiting: 0 } },
    ...changes,
  }
}

function previewOf(kind: AnnouncementKind, changes: Partial<AnnouncementPreview> = {}): AnnouncementPreview {
  return {
    announcement: announcementWith({ kind }),
    reach: kind === 'small' ? { telegram: 0, whatsapp: 0 } : { telegram: 12, whatsapp: 3 },
    languages: [{ language: 'ja', shown_in: 'en', people: 12 }],
    ...changes,
  }
}

// GET answers by path: the list, or a draft's preview (a new one each call when given several).
function answerReads(list: Announcement[], ...previews: AnnouncementPreview[]) {
  const shownPreviews = [...previews]
  return vi.spyOn(api, 'getJson').mockImplementation((path: string) => {
    if (!path.endsWith('/preview')) return Promise.resolve({ items: structuredClone(list) })
    const next = shownPreviews.length > 1 ? shownPreviews.shift() : shownPreviews[0]
    return Promise.resolve(structuredClone(next))
  })
}

async function mountPage(list: Announcement[], ...previews: AnnouncementPreview[]) {
  const read = answerReads(list, ...previews)
  const page = mount(AnnouncementsPage)
  await flushPromises()
  return { page, read }
}

const mountForm = (announcement: Announcement | null = null) =>
  mount(AnnouncementForm, { props: { announcement, busy: false } })

afterEach(() => vi.restoreAllMocks())

describe('which text a reader gets', () => {
  const ALL: AnnouncementTexts = { id: ID_TEXT, en: EN_TEXT, ja: JA_TEXT }

  it('gives a Japanese reader Japanese, else English, else Indonesian', () => {
    expect(textFor(ALL, 'ja')).toEqual(JA_TEXT)
    expect(textFor({ ...ALL, ja: null }, 'ja')).toEqual(EN_TEXT)
    expect(textFor({ id: ID_TEXT, en: null, ja: null }, 'ja')).toEqual(ID_TEXT)
  })

  it('gives an English reader English, else Indonesian, and never Japanese', () => {
    expect(textFor(ALL, 'en')).toEqual(EN_TEXT)
    expect(textFor({ id: ID_TEXT, en: null, ja: JA_TEXT }, 'en')).toEqual(ID_TEXT)
    expect(textFor(ALL, 'id')).toEqual(ID_TEXT)
  })
})

describe('the announcement form', () => {
  it('refuses to save without an Indonesian title and text, and says so', async () => {
    const form = mountForm()
    await form.get('[data-test=save]').trigger('submit')
    expect(form.emitted('save')).toBeUndefined()
    expect(form.get('[data-test=title-id-problem]').text()).toBe('Required.')
    expect(form.get('[data-test=body-id-problem]').text()).toBe('Required.')
  })

  it('refuses a title over 80 characters, counting as it is typed', async () => {
    const form = mountForm()
    await form.get('[data-test=title-id]').setValue('a'.repeat(MAX_TITLE_CHARS + 1))
    await form.get('[data-test=body-id]').setValue(ID_TEXT.body)
    expect(form.get('[data-test=title-id-count]').text()).toBe('81 / 80')
    expect(form.get('[data-test=title-id-problem]').text()).toBe('At most 80 characters.')
    await form.get('form').trigger('submit')
    expect(form.emitted('save')).toBeUndefined()
  })

  it('refuses a text over 600 characters', async () => {
    const form = mountForm()
    await form.get('[data-test=title-id]').setValue(ID_TEXT.title)
    await form.get('[data-test=body-id]').setValue('b'.repeat(MAX_BODY_CHARS + 1))
    await form.get('form').trigger('submit')
    expect(form.emitted('save')).toBeUndefined()
    expect(form.get('[data-test=body-id-problem]').text()).toBe('At most 600 characters.')
  })

  it('offers every kind at once, each saying where it goes', () => {
    const form = mountForm()
    const kinds = form.findAll('[data-test=kind-picker] label')
    expect(kinds).toHaveLength(3)
    expect(kinds[2]!.text()).toContain('Maintenance')
    expect(kinds[1]!.text()).toContain('Telegram')
  })

  it('asks for an end time before saving maintenance', async () => {
    const form = mountForm()
    await form.get('[data-test=kind-maintenance] input').setValue(true)
    await form.get('[data-test=title-id]').setValue(ID_TEXT.title)
    await form.get('[data-test=body-id]').setValue(ID_TEXT.body)
    await form.get('form').trigger('submit')
    expect(form.emitted('save')).toBeUndefined()
    expect(form.get('[data-test=ends-at-problem]').text()).toBe('Pick when the maintenance ends.')
  })

  it('needs a title and a text once English is begun, and opens its fold to say so', async () => {
    const form = mountForm()
    await form.get('[data-test=title-id]').setValue(ID_TEXT.title)
    await form.get('[data-test=body-id]').setValue(ID_TEXT.body)
    await form.get('[data-test=title-en]').setValue(EN_TEXT.title)
    await form.get('form').trigger('submit')
    expect(form.emitted('save')).toBeUndefined()
    expect(form.get('[data-test=fold-en]').attributes('aria-expanded')).toBe('true')
    expect(form.get('[data-test=body-en-problem]').text()).toBe('Required.')
  })

  it('sends a maintenance end time with the browser’s zone, at the moment picked', () => {
    const sent = momentFromInput('2027-01-05T22:00')
    expect(sent).toMatch(/^2027-01-05T22:00:00[+-]\d\d:\d\d$/)
    expect(new Date(sent).getTime()).toBe(new Date('2027-01-05T22:00').getTime())
  })
})

describe('the preview', () => {
  const mountPreview = (preview: AnnouncementPreview) =>
    mount(AnnouncementPreviewView, { props: { preview, busy: false } })

  it('says a big one goes to the bell, Telegram now and WhatsApp with the next message', () => {
    const where = mountPreview(previewOf('big')).get('[data-test=where]').text()
    expect(where).toContain('The bell: everyone who opens the web.')
    expect(where).toContain('Telegram: 12 people, straight away.')
    expect(where).toContain('WhatsApp: 3 people, with their next message.')
  })

  it('tells each language’s readers which text they get, in a sentence', () => {
    const preview = mountPreview(previewOf('big'))
    expect(preview.get('[data-test=languages]').text()).toBe('12 people read Japanese: they get the English text.')
  })

  it('says a sent chat message can’t be taken back, for big and maintenance', () => {
    expect(mountPreview(previewOf('big')).find('[data-test=cant-take-back]').exists()).toBe(true)
    expect(mountPreview(previewOf('maintenance')).find('[data-test=cant-take-back]').exists()).toBe(true)
  })

  it('says a small one goes to the bell only, with no chat message and no take-back line', () => {
    const preview = mountPreview(previewOf('small'))
    expect(preview.get('[data-test=where]').text()).toContain('a small update is in the bell only')
    expect(preview.find('[data-test=cant-take-back]').exists()).toBe(false)
    expect(preview.find('[data-test=look-chat]').exists()).toBe(false)
  })

  it('shows a Japanese reader the English text when Japanese is blank', async () => {
    const preview = mountPreview(
      previewOf('big', { announcement: announcementWith({ texts: { id: ID_TEXT, en: EN_TEXT, ja: null } }) }),
    )
    await preview.findAll('[role=radio]')[2]!.trigger('click')
    expect(preview.get('[data-test=look-bell]').text()).toContain(EN_TEXT.title)
    expect(preview.get('[data-test=look-chat]').text()).toContain(EN_TEXT.body)
  })
})

describe('the Pengumuman page', () => {
  it('saves a new draft in the contract’s shape, then opens its preview', async () => {
    const { page } = await mountPage([], previewOf('small'))
    const create = vi.spyOn(api, 'postJson').mockResolvedValue(announcementWith({ kind: 'small' }))
    await page.get('[data-test=write]').trigger('click')
    await page.get('[data-test=title-id]').setValue(`  ${ID_TEXT.title} `)
    await page.get('[data-test=body-id]').setValue(ID_TEXT.body)
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(create).toHaveBeenCalledWith('/api/admin/announcements', {
      kind: 'small',
      texts: { id: ID_TEXT, en: null, ja: null },
      ends_at: null,
    })
    expect(page.find('[data-test=announcement-preview]').exists()).toBe(true)
    expect(page.text()).toContain('Draft saved.')
  })

  it('leaves the form by Cancel without saving', async () => {
    const { page } = await mountPage([])
    const save = vi.spyOn(api, 'postJson')
    await page.get('[data-test=write]').trigger('click')
    await page.get('[data-test=cancel]').trigger('click')
    expect(page.find('[data-test=announcement-form]').exists()).toBe(false)
    expect(save).not.toHaveBeenCalled()
  })

  it('publishes with the updated_at the preview showed, then shows the list', async () => {
    const { page } = await mountPage([announcementWith()], previewOf('big'))
    const publish = vi.spyOn(api, 'postJson').mockResolvedValue(announcementWith({ state: 'live' }))
    await page.get('[data-test=preview]').trigger('click')
    await flushPromises()
    await page.get('[data-test=publish]').trigger('click')
    await flushPromises()
    expect(publish).toHaveBeenCalledWith('/api/admin/announcements/a1/publish', { updated_at: '2026-12-28T02:05:00Z' })
    expect(page.find('[data-test=announcement-preview]').exists()).toBe(false)
    expect(page.text()).toContain('Published.')
  })

  it('says a draft edited since the preview was, and loads the preview again', async () => {
    const edited = previewOf('big', { announcement: announcementWith({ updated_at: '2026-12-28T03:00:00Z' }) })
    const { page, read } = await mountPage([announcementWith()], previewOf('big'), edited)
    const publish = vi.spyOn(api, 'postJson').mockRejectedValueOnce(new ApiError(CONFLICT, 'changed'))
    await page.get('[data-test=preview]').trigger('click')
    await flushPromises()
    await page.get('[data-test=publish]').trigger('click')
    await flushPromises()
    expect(page.get('[role=alert]').text()).toContain('was edited since the preview opened')
    expect(read).toHaveBeenCalledWith('/api/admin/announcements/a1/preview')
    expect(read.mock.calls.filter(([path]) => path.endsWith('/preview'))).toHaveLength(2)
    publish.mockResolvedValue(announcementWith({ state: 'live' }))
    await page.get('[data-test=publish]').trigger('click')
    expect(publish).toHaveBeenLastCalledWith('/api/admin/announcements/a1/publish', {
      updated_at: '2026-12-28T03:00:00Z',
    })
  })

  it('asks before taking a live one down, saying sent messages stay sent', async () => {
    const live = announcementWith({ state: 'live', published_at: '2026-12-28T04:00:00Z' })
    const { page } = await mountPage([live])
    const takeDown = vi.spyOn(api, 'postJson').mockResolvedValue({ ...live, state: 'taken_down' })
    await page.get('[data-test=take-down]').trigger('click')
    expect(takeDown).not.toHaveBeenCalled()
    expect(page.get('[data-test=sent-stays]').text()).toBe('Messages already sent can’t be taken back.')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(takeDown).toHaveBeenCalledWith('/api/admin/announcements/a1/take-down')
  })

  it('asks before deleting a draft', async () => {
    const { page } = await mountPage([announcementWith()])
    const remove = vi.spyOn(api, 'deleteJson').mockResolvedValue({ status: 'deleted' })
    await page.get('[data-test=delete]').trigger('click')
    expect(remove).not.toHaveBeenCalled()
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(remove).toHaveBeenCalledWith('/api/admin/announcements/a1')
  })

  it('shows how many chat messages a live big one sent', async () => {
    const told = { telegram: { sent: 10, gone: 1, waiting: 1 }, whatsapp: { sent: 2, waiting: 1 } }
    const { page } = await mountPage([announcementWith({ state: 'live', published_at: '2026-12-28T04:00:00Z', told })])
    expect(page.get('[data-test=told-telegram]').text()).toBe('Telegram: 10 sent, 1 couldn’t be reached, 1 waiting')
    expect(page.get('[data-test=told-whatsapp]').text()).toBe('WhatsApp: 2 sent, 1 waiting for their next message')
  })

  it('says when the list is empty', async () => {
    const { page } = await mountPage([])
    expect(page.find('[data-test=empty-state]').text()).toContain('No announcements yet.')
  })
})

describe('the Pengumuman menu item', () => {
  const ADMIN: Viewer = { isApproved: true, isAdmin: true }
  const names = (viewer: Viewer, list: string[]) => listedFor(viewer, list).map((page) => page.name)

  it('is listed for the admin alone, after Pembayaran', () => {
    expect(names(ADMIN, SIDEBAR)).toContain('announcements')
    expect(names(ADMIN, MORE)).toContain('announcements')
    expect(SIDEBAR.indexOf('announcements')).toBe(SIDEBAR.indexOf('payments') + 1)
    expect(names({ ...ADMIN, isAdmin: false }, SIDEBAR)).not.toContain('announcements')
  })
})
