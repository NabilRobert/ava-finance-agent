// The Google Sheet card on the Account page (A6a, D62; boards SheetOff, SheetConnected,
// SheetLost, SheetPaused, SheetError and the two confirms): what each state shows, what each
// button sends to Yosan, and that the theme picked on Account follows to a connected sheet.
// What Yosan does with each call is tested against Yosan itself (tests/ava/sheet/test_sheet_*.py).
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { takeOfferedLangs } from '@/i18n'
import { LANGS } from '@/lib/preferences'
import * as api from '@/lib/api'
import {
  followStyle,
  isGoogleDown,
  loadSheet,
  minutesLeft,
  sheetState,
  type SheetConnection,
  type SheetState,
} from '@/lib/sheet'
import { signOut } from '@/lib/session'
import SheetCard from '@/components/sheet/SheetCard.vue'

// Japanese switched on for these tests: it is off, not deleted (D154), and they keep it
// working for the day it comes back.
beforeEach(() => takeOfferedLangs(LANGS, 'en'))

const LINK = 'https://docs.google.com/spreadsheets/d/1aB3xQ9kLm7Tz2Vw'
const CONNECTED: SheetConnection = {
  status: 'connected',
  connected_at: '2026-12-14T03:00:00Z',
  written_at: '2026-12-14T03:32:00Z',
  failing_since: null,
  lost_reason: null,
  link: LINK,
  theme: 'ff4',
  language: 'id',
}
const STATE: SheetState = {
  assets_on: true,
  is_on: true,
  notice_version: 1,
  entries_on: false,
  entries_notice_version: 1,
  address: 'yosan-sheets@example.iam.gserviceaccount.com',
  time_zone: 'Asia/Jakarta',
  connection: CONNECTED,
}
const OFF: SheetState = { ...STATE, is_on: false, connection: null }
const STUBS = { stubs: { teleport: true } }

const NOTICE = { version: 1, language: 'en', text: '# Your Google Sheet\n\nIn your own Drive.' }

// Yosan's answers: the notice, or the sheet's state (or the read's failure).
function answering(state: SheetState | Error): void {
  vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
    if (path === '/api/sheet/notice') return NOTICE
    if (state instanceof Error) throw state
    return structuredClone(state)
  })
}

async function cardWith(state: SheetState | Error) {
  answering(state)
  const card = mount(SheetCard, { global: STUBS })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return card
}

afterEach(() => {
  vi.restoreAllMocks()
  Object.assign(sheetState, { state: null, isUnavailable: false, hasFailed: false, code: null, isReplacing: false })
})

describe('the sheet card', () => {
  it('while off says what it is and offers the notice', async () => {
    const card = await cardWith(OFF)
    expect(card.get('[data-test=sheet-status]').text()).toBe('Off')
    await card.get('[data-test=read-sheet-notice]').trigger('click')
    await flushPromises()
    await vi.dynamicImportSettled()
    expect(card.text()).toContain('Switch the Google Sheet on?')
  })

  it("forgets the last person's sheet on sign-out, and shows the next person's own", async () => {
    const first = await cardWith(STATE)
    first.unmount() // signing out swaps the page; nothing reloads
    vi.spyOn(api, 'postJson').mockResolvedValue({})
    await signOut()
    const isForgotten = sheetState.state === null
    vi.restoreAllMocks()
    const next = await cardWith(OFF)
    expect(isForgotten).toBe(true)
    expect(next.find('[data-test=open-sheet]').exists()).toBe(false)
  })

  it('reads the sheet again each time it shows, so one connected on Telegram meanwhile shows', async () => {
    const before = await cardWith(OFF)
    before.unmount()
    vi.restoreAllMocks()
    const after = await cardWith(STATE)
    expect(after.find('[data-test=open-sheet]').exists()).toBe(true)
  })

  it('drops a read still on its way when the person signs out', async () => {
    let answer: (state: SheetState) => void = () => undefined
    vi.spyOn(api, 'getJson').mockReturnValue(new Promise((resolve) => (answer = resolve)))
    vi.spyOn(api, 'postJson').mockResolvedValue({})
    const reading = loadSheet()
    await signOut()
    answer(structuredClone(STATE))
    await reading
    expect(sheetState.state).toBeNull()
  })

  it('stays hidden on a server without a Google key', async () => {
    const card = await cardWith(new api.ApiError(503, 'GOOGLE_SHEETS_KEY_FILE is not set'))
    expect(card.find('[data-test=sheet-card]').exists()).toBe(false)
  })

  it('says it could not load, with a retry, when the read fails', async () => {
    const card = await cardWith(new api.ApiError(500, 'boom'))
    expect(card.text()).toContain("The Google Sheet couldn't load.")
  })

  it('while connected opens the sheet in a new tab and says when it was updated', async () => {
    const card = await cardWith(STATE)
    const open = card.get('[data-test=open-sheet]')
    expect(open.attributes('href')).toBe(LINK)
    expect(open.attributes('target')).toBe('_blank')
    expect(card.get('[data-test=sheet-updated]').text()).toMatch(/^Updated 14 Dec/)
  })

  it('while connected says the sheet is read-only and changes belong in Yosan', async () => {
    const card = await cardWith(STATE)
    const note = card.get('[data-test=sheet-read-only]').text()
    expect(note).toContain("Yosan doesn't read changes made there")
    expect(note).toContain('Change your entries and assets in Yosan')
  })

  it('before the first write says it is being filled in', async () => {
    const card = await cardWith({ ...STATE, connection: { ...CONNECTED, written_at: null } })
    expect(card.get('[data-test=sheet-updated]').text()).toBe('Being filled in: it shows your assets in a moment.')
  })

  it('sets the sheet’s language from its own control', async () => {
    const patch = vi.spyOn(api, 'patchJson').mockResolvedValue({ language: 'ja', theme: 'ff4' })
    const card = await cardWith(STATE)
    await card.get('[role=radio][aria-checked=false]:last-child').trigger('click')
    await flushPromises()
    expect(patch).toHaveBeenCalledWith('/api/sheet', { language: 'ja' })
    expect(sheetState.state?.connection?.language).toBe('ja')
  })

  it('says so when Perbarui sekarang was tapped less than a minute ago', async () => {
    vi.spyOn(api, 'postJson').mockRejectedValue(new api.ApiError(429, 'refreshed_recently'))
    const card = await cardWith(STATE)
    await card.get('[data-test=refresh-sheet]').trigger('click')
    await flushPromises()
    expect(card.text()).toContain('It was updated less than a minute ago.')
  })

  it('when paused says so in its pill and Yosan was told, with no Update now to refuse', async () => {
    const card = await cardWith({ ...STATE, connection: { ...CONNECTED, status: 'paused' } })
    expect(card.get('[data-test=sheet-status]').text()).toContain('Paused')
    expect(card.get('[data-test=sheet-paused]').attributes('role')).toBe('status')
    expect(card.find('[data-test=refresh-sheet]').exists()).toBe(false)
  })

  it('a paused sheet offers Coba lagi, and a write that goes through brings it back', async () => {
    const card = await cardWith({ ...STATE, connection: { ...CONNECTED, status: 'paused' } })
    expect(card.get('[data-test=sheet-paused]').text()).toContain('you can try again below')
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({ status: 'connected' })
    answering(STATE)
    await card.get('[data-test=retry-sheet]').trigger('click')
    await flushPromises()
    expect(post).toHaveBeenCalledWith('/api/sheet/retry')
    expect(card.text()).toContain('Your sheet is back')
    expect(card.find('[data-test=retry-sheet]').exists()).toBe(false)
  })

  it("Coba lagi on a still-paused sheet says it's still refused", async () => {
    const paused = { ...STATE, connection: { ...CONNECTED, status: 'paused' as const } }
    const card = await cardWith(paused)
    vi.spyOn(api, 'postJson').mockResolvedValue({ status: 'paused' })
    await card.get('[data-test=retry-sheet]').trigger('click')
    await flushPromises()
    expect(card.text()).toContain('Still not working.')
    expect(card.find('[data-test=sheet-paused]').exists()).toBe(true)
    expect(card.find('[data-test=retry-sheet]').exists()).toBe(true)
  })

  it('when lost because shared as Viewer says to make it Editor, and Coba lagi brings it back', async () => {
    const lost = { ...STATE, connection: { ...CONNECTED, status: 'lost' as const, lost_reason: 'forbidden' as const } }
    const card = await cardWith(lost)
    const warning = card.get('[data-test=sheet-lost]').text()
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({ status: 'connected' })
    answering(STATE)
    await card.get('[data-test=retry-sheet]').trigger('click')
    await flushPromises()
    expect(warning).toContain('shared as Viewer')
    expect(post).toHaveBeenCalledWith('/api/sheet/retry')
    expect(card.text()).toContain('Your sheet is back')
  })

  it('asks before disconnecting, then switches the sheet off under the notice version', async () => {
    const card = await cardWith(STATE)
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({})
    await card.get('[data-test=disconnect-sheet]').trigger('click')
    await flushPromises()
    await vi.dynamicImportSettled()
    expect(post).not.toHaveBeenCalled()
    answering(OFF)
    await card.get('[data-test=confirm-sheet]').trigger('click')
    await flushPromises()
    expect(post).toHaveBeenCalledWith('/api/sheet', { is_on: false, notice_version: 1 })
    expect(card.text()).toContain('The sheet is disconnected.')
  })

  it('asks before replacing, then shows the connecting steps over the sheet still written', async () => {
    vi.spyOn(api, 'postJson').mockResolvedValue({ code: '7KQ4MX', expires_at: '2099-01-01T00:00:00Z' })
    const card = await cardWith(STATE)
    await card.get('[data-test=replace-sheet]').trigger('click')
    await flushPromises()
    await vi.dynamicImportSettled()
    await card.get('[data-test=confirm-sheet]').trigger('click')
    await flushPromises()
    expect(card.get('[data-test=sheet-status]').text()).toContain('Connected')
    expect(card.find('[data-test=keep-sheet]').exists()).toBe(true)
  })
})

describe('the theme picked on Account', () => {
  it('goes to a connected sheet', async () => {
    sheetState.state = structuredClone(STATE)
    const patch = vi.spyOn(api, 'patchJson').mockResolvedValue({ language: 'id', theme: 'dun' })
    await followStyle('dun')
    expect(patch).toHaveBeenCalledWith('/api/sheet', { theme: 'dun' })
  })

  it('asks nothing without a connected sheet, or when it is the same', async () => {
    const patch = vi.spyOn(api, 'patchJson')
    sheetState.state = structuredClone(OFF)
    await followStyle('dun')
    sheetState.state = structuredClone(STATE)
    await followStyle('ff4')
    expect(patch).not.toHaveBeenCalled()
  })
})

describe('the sheet’s timings', () => {
  const NOW = new Date('2026-12-15T12:00:00Z')

  it('call Google down only after a whole day of failing', () => {
    const since = (iso: string) => ({ ...CONNECTED, failing_since: iso })
    expect(isGoogleDown(since('2026-12-14T12:00:01Z'), NOW)).toBe(false)
    expect(isGoogleDown(since('2026-12-14T12:00:00Z'), NOW)).toBe(true)
    expect(isGoogleDown(CONNECTED, NOW)).toBe(false)
  })

  it('round a code’s minutes left, and stop at none', () => {
    expect(minutesLeft('2026-12-15T12:29:59Z', NOW)).toBe(30)
    expect(minutesLeft('2026-12-15T11:59:00Z', NOW)).toBe(0)
  })
})
