// The Aset page's way to the Google Sheet (D62; a decision of 2026-12-17): a row leading to
// the sheet's own page while assets are on, on the full page and the empty one, and none
// while assets are off. The page is tests/sheetPage.test.ts's, the card sheetCard.test.ts's.
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { assetsState, type Worth } from '@/lib/assets'
import { sheetState, type SheetState } from '@/lib/sheet'
import AssetsPage from '@/pages/AssetsPage.vue'
import { aLine, aWorth } from './assetsFixtures'

const ON = { is_on: true, notice_version: 1, chosen_at: '2026-12-14T03:00:00Z', channel: 'web' }
const OFF = { ...ON, is_on: false, chosen_at: null, channel: null }
const HISTORY = { home_currency: 'IDR', points: [{ day: '2026-12-14', owned: 0, owed: 0, net: 0, excluded: 0 }] }
const SHEET_OFF: SheetState = {
  assets_on: true,
  is_on: false,
  notice_version: 1,
  entries_on: false,
  entries_notice_version: 1,
  address: 'yosan-sheets@example.iam.gserviceaccount.com',
  time_zone: 'Asia/Jakarta',
  connection: null,
}
const STUBS = { stubs: { teleport: true, RouterLink: RouterLinkStub } }

async function pageWith(worth: Worth, choice: object = ON) {
  const routes: Record<string, unknown> = {
    '/api/assets': choice,
    '/api/assets/worth': worth,
    '/api/assets/history': HISTORY,
    '/api/sheet': SHEET_OFF,
  }
  vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
    if (path in routes) return structuredClone(routes[path])
    throw new api.ApiError(404, 'not here')
  })
  const page = mount(AssetsPage, { global: STUBS })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return page
}

afterEach(() => {
  vi.restoreAllMocks()
  assetsState.choice = null
  Object.assign(sheetState, { state: null, isUnavailable: false, hasFailed: false, code: null, isReplacing: false })
})

function sheetLinkOn(page: Awaited<ReturnType<typeof pageWith>>): string | undefined {
  const link = page.findAllComponents(RouterLinkStub).find((found) => found.attributes('data-test') === 'sheet-link')
  return link?.props('to') as string | undefined
}

describe('the way to the Google Sheet on the Aset page', () => {
  it('leads to the sheet page beside the holdings while assets are on', async () => {
    const page = await pageWith(aWorth([aLine({ holding_id: 'land', kind: 'property', name: 'Land' })]))
    expect(sheetLinkOn(page)).toBe('/sheet')
  })

  it('says the sheet is read-only, so holdings are changed here', async () => {
    const page = await pageWith(aWorth([aLine({ holding_id: 'land', kind: 'property', name: 'Land' })]))
    expect(page.get('[data-test=sheet-read-only]').text()).toBe('Read-only. Change your assets here, not in the sheet.')
  })

  it('is on the empty page too, under the ways to start', async () => {
    const page = await pageWith(aWorth([]))
    expect(sheetLinkOn(page)).toBe('/sheet')
  })

  it('is not there while assets are off', async () => {
    const page = await pageWith(aWorth([]), OFF)
    expect(sheetLinkOn(page)).toBeUndefined()
  })
})
