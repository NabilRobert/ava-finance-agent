// The Google Sheet's card on the Aset page (D62; moved there from Account on 2026-12-17): it
// sits with the holdings it shows while assets are on, on the full page and the empty one,
// and isn't there while assets are off. The card itself is tests/sheetCard.test.ts's.
import { flushPromises, mount } from '@vue/test-utils'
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
  address: 'yosan-sheets@example.iam.gserviceaccount.com',
  time_zone: 'Asia/Jakarta',
  connection: null,
}
const STUBS = { stubs: { teleport: true, RouterLink: true } }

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

describe('the Google Sheet on the Aset page', () => {
  it('sits with the holdings while assets are on', async () => {
    const page = await pageWith(aWorth([aLine({ holding_id: 'land', kind: 'property', name: 'Land' })]))
    expect(page.find('[data-test=sheet-card]').exists()).toBe(true)
  })

  it('is offered on the empty page too, under the ways to start', async () => {
    const page = await pageWith(aWorth([]))
    expect(page.find('[data-test=sheet-card]').exists()).toBe(true)
  })

  it('is not there while assets are off', async () => {
    const page = await pageWith(aWorth([]), OFF)
    expect(page.find('[data-test=sheet-card]').exists()).toBe(false)
  })
})
