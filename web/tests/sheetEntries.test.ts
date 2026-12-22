// The Catatan tabs' switch on the sheet card (sheet 2.1, section 2, D49): on only under its
// own notice, off without one, and shown only while a sheet is connected and reachable.
// What Yosan does with each choice is tested against Yosan itself (tests/ava/sheet/test_sheet_entries*.py).
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { sheetState, type SheetConnection, type SheetState } from '@/lib/sheet'
import SheetCard from '@/components/sheet/SheetCard.vue'

const CONNECTED: SheetConnection = {
  status: 'connected',
  connected_at: '2026-12-14T03:00:00Z',
  written_at: '2026-12-14T03:32:00Z',
  failing_since: null,
  lost_reason: null,
  link: 'https://docs.google.com/spreadsheets/d/1aB3xQ9kLm7Tz2Vw',
  theme: 'ff4',
  language: 'id',
}
const STATE: SheetState = {
  assets_on: true,
  is_on: true,
  notice_version: 1,
  entries_on: false,
  entries_notice_version: 2,
  address: 'yosan-sheets@example.iam.gserviceaccount.com',
  time_zone: 'Asia/Jakarta',
  connection: CONNECTED,
}
const ENTRIES_NOTICE = { version: 2, language: 'en', text: '# Entries in your Google Sheet' }

function answering(state: SheetState): void {
  vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
    if (path === '/api/sheet/entries/notice') return ENTRIES_NOTICE
    return structuredClone(state)
  })
}

async function settle(): Promise<void> {
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
}

async function cardWith(state: SheetState) {
  answering(state)
  const card = mount(SheetCard, { global: { stubs: { teleport: true } } })
  await settle()
  return card
}

afterEach(() => {
  vi.restoreAllMocks()
  Object.assign(sheetState, { state: null, isUnavailable: false, hasFailed: false, code: null, isReplacing: false })
})

describe('the Catatan switch', () => {
  it('switches on only through its notice, under the version shown', async () => {
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({})
    const card = await cardWith(STATE)
    await card.get('[data-test=entries-switch]').trigger('click')
    await settle()
    expect(post).not.toHaveBeenCalled()
    expect(card.text()).toContain('Switch the Entries tab on?')
    answering({ ...STATE, entries_on: true })
    await card.get('[data-test=switch-on]').trigger('click')
    await settle()
    expect(post).toHaveBeenCalledWith('/api/sheet/entries', { is_on: true, notice_version: 2 })
    expect(card.get('[data-test=entries-switch]').attributes('aria-checked')).toBe('true')
  })

  it('switches off at once, and says what is written stays', async () => {
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({})
    const card = await cardWith({ ...STATE, entries_on: true })
    answering(STATE)
    await card.get('[data-test=entries-switch]').trigger('click')
    await settle()
    expect(post).toHaveBeenCalledWith('/api/sheet/entries', { is_on: false, notice_version: 2 })
    expect(card.text()).toContain("What's written stays in the sheet.")
  })

  it('is not offered while the sheet is lost', async () => {
    const lost = { ...STATE, connection: { ...CONNECTED, status: 'lost' as const, lost_reason: 'not_found' as const } }
    const card = await cardWith(lost)
    expect(card.find('[data-test=sheet-entries]').exists()).toBe(false)
  })

  it('leaves a lost sheet without the switched-off note', async () => {
    const lost = { ...STATE, connection: { ...CONNECTED, status: 'lost' as const, lost_reason: 'not_found' as const } }
    const card = await cardWith(lost)
    expect(card.find('[data-test=read-sheet-notice]').exists()).toBe(false)
  })

  it('is not offered before a sheet is connected', async () => {
    const card = await cardWith({ ...STATE, connection: null })
    expect(card.find('[data-test=sheet-entries]').exists()).toBe(false)
  })
})
