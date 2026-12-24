// The Assets page and its sheets (boards Aset, AsetEmpty, AsetAddError, AsetDrawerEdit,
// AsetOptIn, AsetDelete3, MoreAsetOff, MoreAsetOn): the empty page's way to start, the totals
// and shares, the Add form's checks and Yosan's refusals, fixing a typo in a row, switching
// on under the notice shown, the typed word before a delete, a pending deletion and its undo,
// and More while off or on.
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { assetsState, type DeletionFacts, type HoldingDetail, type Worth } from '@/lib/assets'
import { session } from '@/lib/session'
import { deletionState, scheduleDeletion } from '@/lib/holdingDeletion'
import AssetsAccountSection from '@/components/assets/AssetsAccountSection.vue'
import AssetsDeleteSheet from '@/components/assets/AssetsDeleteSheet.vue'
import AssetsOptIn from '@/components/assets/AssetsOptIn.vue'
import AssetsPage from '@/pages/AssetsPage.vue'
import MorePage from '@/pages/MorePage.vue'
import { aLine, aWorth } from './assetsFixtures'

const ON = { is_on: true, notice_version: 1, chosen_at: '2026-12-14T03:00:00Z', channel: 'web' }
const OFF = { ...ON, is_on: false, chosen_at: null, channel: null }
const NOTICE = { version: 1, language: 'en', text: '# Assets in Yosan\n\nOnly you see them.' }
const HISTORY = { home_currency: 'IDR', points: [{ day: '2026-12-14', owned: 0, owed: 0, net: 0, excluded: 0 }] }
const STUBS = { stubs: { teleport: true, RouterLink: true } }

const WORTH: Worth = aWorth([
  aLine({ holding_id: 'land', kind: 'property', name: 'Land in Bogor', value: 820_000_000 }),
  aLine({ holding_id: 'gold', kind: 'gold', name: 'Gold bar', unit: 'XAU', amount_minor: 10000, value: 180_000_000 }),
  aLine({ holding_id: 'riyal', kind: 'foreign_currency', name: 'Riyal', unit: 'SAR', value: null }),
  aLine({ holding_id: 'loan', side: 'owed', kind: 'loan', name: 'Motorbike loan', value: 6_400_000 }),
])

const GOLD: HoldingDetail = {
  holding_id: 'gold',
  side: 'owned',
  kind: 'gold',
  custom_kind_id: null,
  name: 'Gold bar',
  description: 'Antam, in the safe',
  unit: 'XAU',
  added_on: '2026-03-15',
  changed_on: '2026-12-02',
  closed_on: null,
  yearly_rate_bps: null,
  purchase_price_minor: null,
  purchase_currency: null,
  purchase_on: null,
  is_liquid_chosen: null,
  amounts: [
    { amount_id: 'a1', on_day: '2026-12-02', amount_minor: 10000, edited_at: null },
    { amount_id: 'a2', on_day: '2026-08-15', amount_minor: 7500, edited_at: null },
  ],
  line: WORTH.lines[1] ?? null,
}

// Yosan's answers by address; anything else is "not here".
function answering(routes: Record<string, unknown>): void {
  vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
    if (path in routes) return routes[path]
    throw new api.ApiError(404, 'not here')
  })
}

async function settle(): Promise<void> {
  await flushPromises()
  await vi.dynamicImportSettled() // the sheets load when first opened
  await flushPromises()
}

async function pageWith(worth: Worth, choice: object = ON) {
  answering({
    '/api/assets': choice,
    '/api/assets/worth': worth,
    '/api/assets/history': HISTORY,
    '/api/assets/notice': NOTICE,
    '/api/assets/holdings/gold': GOLD,
  })
  const page = mount(AssetsPage, { global: STUBS })
  await settle()
  return page
}

afterEach(() => {
  vi.restoreAllMocks()
  assetsState.choice = null
  session.me = null
})

describe('the Assets page', () => {
  it('shows three ways to start when there are no holdings yet', async () => {
    const page = await pageWith(aWorth([]))
    expect(page.find('[data-test=assets-empty]').text()).toContain('Start here')
    expect(page.find('[data-test=net-worth]').text()).toContain('No holdings yet')
  })

  it('shows the net worth with what is owned and owed', async () => {
    const card = (await pageWith(WORTH)).get('[data-test=net-worth]')
    expect(card.get('[data-test=owned]').text()).toBe('Rp1.000.000.000')
    expect(card.get('[data-test=owed]').text()).toBe('Rp6.400.000')
    expect(card.get('[data-test=excluded]').text()).toBe('Excluding 1 holding: no price yet')
  })

  it('gives each kind its share, and what is owed below zero', async () => {
    const page = await pageWith(WORTH)
    expect(page.get('[data-test=kind-property]').text()).toContain('82%')
    expect(page.get('[data-test=kind-loan]').text()).toContain('−Rp6.400.000')
  })

  it('offers the notice while assets are off', async () => {
    const page = await pageWith(WORTH, OFF)
    expect(page.find('[data-test=assets-offer]').exists()).toBe(true)
    expect(page.get('[data-test=notice]').text()).toContain('Only you see them.')
  })
})

describe('adding a holding', () => {
  async function addSheet() {
    const page = await pageWith(WORTH)
    await page.get('[data-test=add-holding]').trigger('click')
    await settle()
    return page
  }

  it('says what is missing and sends nothing', async () => {
    const page = await addSheet()
    const post = vi.spyOn(api, 'postJson')
    await page.get('form').trigger('submit')
    expect(page.text()).toContain('Check 3 fields below.')
    expect(post).not.toHaveBeenCalled()
  })

  it("says Yosan's card-number refusal on the form", async () => {
    const page = await addSheet()
    vi.spyOn(api, 'postJson').mockRejectedValue(new api.ApiError(422, 'sensitive_number'))
    await page.get('[data-test=kind-savings]').trigger('click')
    await page.get('[data-test=holding-name]').setValue('1234567890')
    await page.get('[data-test=holding-amount]').setValue('5000000')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(page.text()).toContain('The name or description looks like an account or card number.')
  })
})

describe("a holding's description", () => {
  it('shows under its name in the drawer', async () => {
    const page = await pageWith(WORTH)
    await page.findAll('[data-test=holding-row]')[1]!.trigger('click')
    await settle()
    expect(page.get('[data-test=holding-description-text]').text()).toBe('Antam, in the safe')
  })
})

describe('fixing a typo in the amount history', () => {
  it('sends the row’s new day and amount', async () => {
    const page = await pageWith(WORTH)
    await page.findAll('[data-test=holding-row]')[1]!.trigger('click')
    await settle()
    const patch = vi.spyOn(api, 'patchJson').mockResolvedValue(GOLD)
    await page.findAll('[data-test=fix-amount]')[1]!.trigger('click')
    await page.get('[data-test=amount-value]').setValue('7.25')
    await page.get('[data-test=amount-save]').trigger('click')
    expect(patch).toHaveBeenCalledWith('/api/assets/holdings/gold/amounts/a2', {
      on_day: '2026-08-15',
      amount_minor: 7250,
    })
  })
})

describe('switching assets on', () => {
  it('records the notice version shown', async () => {
    answering({ '/api/assets/notice': NOTICE, '/api/assets': ON })
    const post = vi.spyOn(api, 'postJson').mockResolvedValue({ is_on: true, notice_version: 1 })
    const sheet = mount(AssetsOptIn, { global: STUBS })
    await settle()
    await sheet.get('[data-test=switch-on]').trigger('click')
    await flushPromises()
    expect(post).toHaveBeenCalledWith('/api/assets', { is_on: true, notice_version: 1 })
    expect(sheet.emitted('switched')).toHaveLength(1)
  })
})

describe('the typed word before a delete', () => {
  const FACTS: DeletionFacts = { count: 4, since: '2026-03-15', delete_after: null, would_delete_on: '2026-12-17' }

  async function atStepThree() {
    const props = { facts: FACTS, net: 1000, currency: 'IDR' as const, busy: false, problem: '' }
    const sheet = mount(AssetsDeleteSheet, { props, global: STUBS })
    await sheet.get('[data-test=delete-next]').trigger('click')
    await sheet.get('[data-test=delete-anyway]').trigger('click')
    return sheet
  }

  it('keeps delete off until the exact word is typed', async () => {
    const sheet = await atStepThree()
    await sheet.get('[data-test=delete-word]').setValue('HAPUS')
    expect(sheet.get('[data-test=delete-confirm]').attributes('disabled')).toBeDefined()
  })

  it('lets the person’s own word through', async () => {
    const sheet = await atStepThree()
    await sheet.get('[data-test=delete-word]').setValue('delete')
    await sheet.get('[data-test=delete-confirm]').trigger('click')
    expect(sheet.emitted('confirm')).toHaveLength(1)
  })
})

describe('a pending deletion of the holdings', () => {
  const PENDING: DeletionFacts = {
    count: 4,
    since: '2026-03-15',
    delete_after: '2026-12-17T05:00:00Z',
    would_delete_on: '2026-12-17',
  }

  afterEach(() => {
    deletionState.facts = null
    deletionState.isJustUndone = false
  })

  it('says the day they go and undoes it on Account', async () => {
    answering({ '/api/assets/deletion': { ...PENDING, delete_after: null } })
    const undo = vi.spyOn(api, 'deleteJson').mockResolvedValue({ cancelled: true })
    assetsState.choice = OFF as typeof assetsState.choice
    deletionState.facts = PENDING
    const section = mount(AssetsAccountSection, { global: STUBS })
    const card = section.get('[data-test=assets-deletion-pending]')
    expect(card.text()).toContain('Holdings deleted on 17 Dec 2026')
    expect(card.text()).toContain('Delete holdings · step 4 of 4')
    await section.get('[data-test=undo-assets-deletion]').trigger('click')
    await flushPromises()
    expect(undo).toHaveBeenCalledWith('/api/assets/deletion')
    expect(section.find('[data-test=assets-deletion-pending]').exists()).toBe(false)
  })
})

describe('choosing to delete the holdings', () => {
  it('says so on the sheet when the facts for the steps can’t load', async () => {
    vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
      if (path === '/api/assets/kinds') return { custom: [], max_custom: 20 }
      throw new TypeError('Failed to fetch') // the deletion's facts and the worth
    })
    assetsState.choice = ON as typeof assetsState.choice
    const section = mount(AssetsAccountSection, { global: STUBS })
    await section.get('[data-test=switch-off]').trigger('click')
    await settle()
    await section.get('[data-test=off-delete]').trigger('click')
    await section.get('[data-test=confirm-off]').trigger('click')
    await settle()
    expect(section.get('[role=alert]').text()).toBe("Yosan can't be reached right now.")
  })
})

describe('the delete steps opened again', () => {
  afterEach(() => {
    deletionState.facts = null
    deletionState.problem = ''
  })

  it('don’t show the problem of an earlier try', async () => {
    vi.spyOn(api, 'postJson').mockRejectedValue(new TypeError('Failed to fetch'))
    await scheduleDeletion() // an earlier try that failed, its sheet since closed
    const facts = { count: 4, since: '2026-03-15', delete_after: null, would_delete_on: '2026-12-17' }
    answering({ '/api/assets/kinds': { custom: [], max_custom: 20 }, '/api/assets/deletion': facts })
    assetsState.choice = ON as typeof assetsState.choice
    const section = mount(AssetsAccountSection, { global: STUBS })
    await section.get('[data-test=switch-off]').trigger('click')
    await settle()
    await section.get('[data-test=off-delete]').trigger('click')
    await section.get('[data-test=confirm-off]').trigger('click')
    await settle()
    await section.get('[data-test=delete-next]').trigger('click')
    await section.get('[data-test=delete-anyway]').trigger('click')
    expect(section.find('[data-test=delete-word]').exists()).toBe(true) // the step that shows a problem
    expect(section.find('[role=alert]').exists()).toBe(false)
  })
})

describe('More', () => {
  async function moreWith(choice: object) {
    session.me = { signed_in: true, status: 'approved', is_admin: false, bot_username: null, bot_id: null }
    answering({ '/api/assets/worth': WORTH })
    assetsState.choice = choice as typeof assetsState.choice
    const page = mount(MorePage, { global: { stubs: { teleport: true, RouterLink: RouterLinkStub } } })
    await settle()
    return page
  }

  it('offers assets, without the Assets row, while they are off', async () => {
    const page = await moreWith(OFF)
    expect(page.find('[data-test=assets-offer]').exists()).toBe(true)
    expect(page.text()).not.toContain('Net worth')
  })

  it('lists Assets with the net worth once they are on', async () => {
    const page = await moreWith(ON)
    expect(page.find('[data-test=assets-offer]').exists()).toBe(false)
    expect(page.text()).toContain('Net worth Rp993.600.000')
  })
})
