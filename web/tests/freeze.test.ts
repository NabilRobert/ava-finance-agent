// The admin's Freeze (D102). The person sees a banner on every page while frozen, and Add and
// Ask are closed while reading stays open. The admin's Freeze asks for a reason before it
// sends one, a frozen row carries a chip and its day, and Unfreeze takes it back.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as api from '@/lib/api'
import App from '@/App.vue'
import HomeShortcuts from '@/components/home/HomeShortcuts.vue'
import { MAX_FREEZE_REASON } from '@/lib/adminPeople'
import { failureMessage } from '@/lib/failure'
import { PAGES, pagesFor } from '@/lib/pages'
import type { ApprovedPerson, Me } from '@/lib/types'
import AdminView from '@/pages/AdminPage.vue'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
  deleteJson: vi.fn(),
}))

beforeEach(() => vi.clearAllMocks())

const PERSON: ApprovedPerson = {
  user_id: 'p1',
  who: 'p1p1p1',
  joined_at: '2026-12-01T09:00:00Z',
  agreement_version: 8,
  has_telegram: true,
  is_you: false,
  display_name: null,
  username: null,
  status: 'approved',
  delete_after: null,
  deletion_requested_by: null,
  frozen_at: null,
  frozen_reason: null,
}
const FROZEN: ApprovedPerson = { ...PERSON, frozen_at: '2026-12-20T09:00:00Z', frozen_reason: 'asked by email' }

function serve(me: Partial<Me>, people: ApprovedPerson[] = []): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
    if (path === '/api/admin/activity') throw new Error('no activity here')
    if (path === '/api/admin/people') return { people, required_version: 5, grace_days: 3, block_grace_days: 7 }
    if (path === '/api/admin/blocked-list') return { count: 0 }
    if (path === '/api/businesses') return { businesses: [] }
    if (path === '/api/admin/approvals') return { users: [], businesses: [], members: [] }
    return { entries: [], totals_minor_units: {}, is_truncated: false, since: '2026-01-01', months: [] }
  })
}

async function openApp(me: Partial<Me>, path: string) {
  serve(me)
  const router = createAvaRouter(createMemoryHistory())
  await router.push(path)
  const app = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return { app, router }
}

async function openAdmin(people: ApprovedPerson[]): Promise<VueWrapper> {
  serve({}, people)
  const page = mount(AdminView)
  await flushPromises()
  return page
}

async function choose(page: VueWrapper, action: string): Promise<void> {
  const row = page.get('[data-test=person-p1p1p1]')
  await row.get('[data-test=person-actions]').trigger('click')
  await row.get(`[data-test=action-${action}]`).trigger('click')
}

const FROZEN_ME: Partial<Me> = { signed_in: true, status: 'approved', is_frozen: true }

describe('a frozen person on the web', () => {
  it('sees the paused banner over the page', async () => {
    const { app } = await openApp(FROZEN_ME, '/')
    expect(app.get('[data-test=frozen-banner]').text()).toContain('paused')
  })

  it('sees no banner when not frozen', async () => {
    const { app } = await openApp({ signed_in: true, status: 'approved' }, '/')
    expect(app.find('[data-test=frozen-banner]').exists()).toBe(false)
  })

  it('is sent from Add and Ask to Home, while Entries stays open', async () => {
    const { router } = await openApp(FROZEN_ME, '/add')
    expect(router.currentRoute.value.path).toBe('/')
    await router.push('/ask')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/')
    await router.push('/entries')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/entries')
  })

  it('sees no Home shortcut into Add or Ask, only Insights', () => {
    const stubs = { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } }
    const shortcuts = mount(HomeShortcuts, { props: { isBusiness: false, isFrozen: true }, global: { stubs } })
    expect(shortcuts.findAll('a').map((link) => link.attributes('href'))).toEqual(['/insights'])
  })

  it('is told a refusal means the pause, not a code', () => {
    expect(failureMessage(new api.ApiError(403, 'frozen'))).toContain('paused')
  })

  it('has Add and Ask closed, and only those', () => {
    const names = PAGES.map((page) => page.name)
    const open = pagesFor({ isApproved: true, isAdmin: false }, names).map((page) => page.name)
    const frozen = pagesFor({ isApproved: true, isAdmin: false, isFrozen: true }, names).map((page) => page.name)
    expect(open.filter((name) => !frozen.includes(name))).toEqual(['add', 'ask'])
  })
})

describe('the admin’s Freeze', () => {
  it('waits for a reason, then sends it and reloads the list', async () => {
    const page = await openAdmin([PERSON])
    vi.mocked(api.postJson).mockResolvedValue({ status: 'frozen' })
    await choose(page, 'freeze')
    const confirm = page.get('[data-test=confirm]')
    expect(confirm.attributes('disabled')).toBeDefined()
    await page.get('[data-test=note]').setValue('  asked by email  ')
    expect(confirm.attributes('disabled')).toBeUndefined()
    await confirm.trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/admin/people/p1/freeze', { reason: 'asked by email' })
    expect(vi.mocked(api.getJson).mock.calls.filter(([path]) => path === '/api/admin/people')).toHaveLength(2)
  })

  it('marks a frozen row with its day and reason, and offers Unfreeze instead', async () => {
    const page = await openAdmin([FROZEN])
    const row = page.get('[data-test=person-p1p1p1]')
    expect(row.find('[data-test=frozen-badge]').exists()).toBe(true)
    expect(row.get('[data-test=frozen-since]').text()).toContain('asked by email')
    await row.get('[data-test=person-actions]').trigger('click')
    const offered = row.findAll('[data-test^=action-]').map((button) => button.attributes('data-test'))
    expect(offered).toEqual(['action-unfreeze', 'action-block', 'action-delete'])
  })

  it('unfreezes with no reason asked', async () => {
    const page = await openAdmin([FROZEN])
    vi.mocked(api.postJson).mockResolvedValue({ status: 'unfrozen' })
    await choose(page, 'unfreeze')
    expect(page.find('[data-test=note]').exists()).toBe(false)
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/admin/people/p1/unfreeze')
  })
})

describe('the Freeze reason box', () => {
  const LIMIT = MAX_FREEZE_REASON

  it('counts the reason against its limit', async () => {
    const page = await openAdmin([PERSON])
    await choose(page, 'freeze')
    await page.get('[data-test=note]').setValue('asked by email')
    expect(page.get('[data-test=note-count]').text()).toBe(`14 / ${LIMIT}`)
    expect(page.find('[data-test=note-too-long]').exists()).toBe(false)
  })

  it('says why Freeze waits when the reason is over the limit', async () => {
    const page = await openAdmin([PERSON])
    await choose(page, 'freeze')
    await page.get('[data-test=note]').setValue('x'.repeat(LIMIT + 1))
    expect(page.get('[data-test=confirm]').attributes('disabled')).toBeDefined()
    expect(page.get('[data-test=note-count]').text()).toBe(`${LIMIT + 1} / ${LIMIT}`)
    expect(page.get('[data-test=note-too-long]').text()).toBe(`The reason can be at most ${LIMIT} characters`)
  })

  it('counts a reason of only spaces as empty, and waits for words', async () => {
    const page = await openAdmin([PERSON])
    await choose(page, 'freeze')
    await page.get('[data-test=note]').setValue('    ')
    expect(page.get('[data-test=note-count]').text()).toBe(`0 / ${LIMIT}`)
    expect(page.get('[data-test=confirm]').attributes('disabled')).toBeDefined()
  })

  it('closes on Escape without freezing', async () => {
    const page = await openAdmin([PERSON])
    await choose(page, 'freeze')
    await page.get('[data-test=confirm-box]').trigger('keydown', { key: 'Escape' })
    expect(page.find('[data-test=confirm-box]').exists()).toBe(false)
    expect(api.postJson).not.toHaveBeenCalled()
  })
})
