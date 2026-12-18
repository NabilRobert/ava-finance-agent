// The Google Sheet's own page (D62; its own page and menu item by a decision of 2026-12-17):
// the card while assets are on, "assets come first" with a way to the Aset page while they're
// off, and "not available yet" on a server without a Google key. Never a blank page.
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { sheetState, type SheetState } from '@/lib/sheet'
import SheetPage from '@/pages/SheetPage.vue'

const SERVICE_UNAVAILABLE = 503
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

async function pageWith(answer: SheetState | Error) {
  vi.spyOn(api, 'getJson').mockImplementation(async () => {
    if (answer instanceof Error) throw answer
    return structuredClone(answer)
  })
  const page = mount(SheetPage, { global: STUBS })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return page
}

afterEach(() => {
  vi.restoreAllMocks()
  Object.assign(sheetState, { state: null, isUnavailable: false, hasFailed: false, code: null, isReplacing: false })
})

describe('the Google Sheet page', () => {
  it('shows the sheet card while assets are on', async () => {
    const page = await pageWith(SHEET_OFF)
    expect(page.find('[data-test=sheet-card]').exists()).toBe(true)
    expect(page.find('[data-test=sheet-assets-first]').exists()).toBe(false)
  })

  it('says assets come first and leads to the Aset page while they are off', async () => {
    const page = await pageWith({ ...SHEET_OFF, assets_on: false })
    expect(page.get('[data-test=sheet-assets-first]').text()).toContain('switch assets on first')
    expect(page.getComponent(RouterLinkStub).props('to')).toBe('/assets')
    expect(page.find('[data-test=sheet-card]').exists()).toBe(false)
  })

  it('says it is not available yet on a server without a Google key', async () => {
    const page = await pageWith(new api.ApiError(SERVICE_UNAVAILABLE, 'no key'))
    expect(page.get('[data-test=sheet-unavailable]').text()).toContain("isn't available yet")
  })
})
