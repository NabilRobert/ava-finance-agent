// The admin's safety tools on the people list (D91): blocked people are listed and marked
// with their deletion day, the filter narrows the list, every tool asks before it sends,
// Delete data waits for the person's tag to be typed, a blocked person is offered Unblock
// and "delete sooner" rather than Undo, and the admin's own row has no tools at all.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { ApprovedPerson } from '@/lib/types'
import AdminView from '@/pages/AdminPage.vue'
import { personWith } from './adminFixtures'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
  deleteJson: vi.fn(),
}))

beforeEach(() => vi.clearAllMocks())

const PERSON = personWith({ agreement_version: 5 })
const BLOCKED: ApprovedPerson = {
  ...PERSON,
  user_id: 'b1',
  who: 'b1b1b1',
  status: 'blocked',
  delete_after: '2026-12-27T10:00:00Z',
  deletion_requested_by: 'block',
}
const ADMIN: ApprovedPerson = { ...PERSON, user_id: 'a1', who: 'a1a1a1', is_you: true, display_name: 'Sample Admin' }

function serve(people: ApprovedPerson[]): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/admin/activity') throw new Error('no activity here')
    if (path === '/api/admin/people') return { people, required_version: 5, grace_days: 3, block_grace_days: 7 }
    if (path === '/api/admin/blocked-list') return { count: 2 }
    return { businesses: [] }
  })
}

async function opened(people: ApprovedPerson[]): Promise<VueWrapper> {
  serve(people)
  const page = mount(AdminView)
  await flushPromises()
  return page
}

async function choose(page: VueWrapper, who: string, action: string): Promise<void> {
  const row = page.get(`[data-test=person-${who}]`)
  await row.get('[data-test=person-actions]').trigger('click')
  await row.get(`[data-test=action-${action}]`).trigger('click')
}

describe('the people list', () => {
  it('marks a blocked person with the day their data goes', async () => {
    const page = await opened([PERSON, BLOCKED])
    const row = page.get('[data-test=person-b1b1b1]')
    expect(row.find('[data-test=blocked-badge]').exists()).toBe(true)
    expect(row.get('[data-test=deleted-after]').text()).toContain('2026')
    expect(page.get('[data-test=person-p1p1p1]').find('[data-test=blocked-badge]').exists()).toBe(false)
  })

  it('filters to the blocked people', async () => {
    const page = await opened([PERSON, BLOCKED])
    const blocked = page.findAll('button').find((button) => button.text() === 'Blocked')
    await blocked?.trigger('click')
    expect(page.find('[data-test=person-b1b1b1]').exists()).toBe(true)
    expect(page.find('[data-test=person-p1p1p1]').exists()).toBe(false)
  })

  it('offers no tools on the admin’s own row', async () => {
    const page = await opened([ADMIN, PERSON])
    expect(page.get('[data-test=person-a1a1a1]').find('[data-test=person-actions]').exists()).toBe(false)
  })
})

describe('someone who pays, doesn’t pay, or never has to (D160)', () => {
  const ROW = '[data-test=person-p1p1p1]'

  it('marks a test user', async () => {
    const page = await opened([personWith({ is_test_user: true })])
    expect(page.get(`${ROW} [data-test=test-user-badge]`).text()).toBe('Test user')
  })

  it('says since when someone is frozen for not paying, and when they are deleted', async () => {
    const page = await opened([personWith({ unpaid_frozen_on: '2026-01-04', unpaid_deleted_on: '2026-02-03' })])
    expect(page.find(`${ROW} [data-test=unpaid-badge]`).exists()).toBe(true)
    expect(page.get(`${ROW} [data-test=unpaid-since]`).text()).toBe(
      'Frozen for not paying since 4 Jan 2026, deleted on 3 Feb 2026',
    )
    expect(page.find(`${ROW} [data-test=frozen-badge]`).exists()).toBe(false)
  })

  it('gives no deletion day while there is none to give', async () => {
    const page = await opened([personWith({ unpaid_frozen_on: '2026-01-04', unpaid_deleted_on: null })])
    expect(page.get(`${ROW} [data-test=unpaid-since]`).text()).toBe('Frozen for not paying since 4 Jan 2026')
  })

  it('marks nobody before their first frozen day', async () => {
    const page = await opened([personWith({ unpaid_frozen_on: '2999-01-04', unpaid_deleted_on: '2999-02-03' })])
    expect(page.find(`${ROW} [data-test=unpaid-badge]`).exists()).toBe(false)
    expect(page.find(`${ROW} [data-test=unpaid-since]`).exists()).toBe(false)
  })
})

describe('the safety tools', () => {
  it('ask before a Block, then send it and reload the list', async () => {
    const page = await opened([PERSON])
    vi.mocked(api.postJson).mockResolvedValue({ status: 'blocked' })
    await choose(page, 'p1p1p1', 'block')
    expect(api.postJson).not.toHaveBeenCalled()
    expect(page.get('[data-test=confirm-box]').text()).toContain('7 days')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/admin/people/p1/block')
    expect(vi.mocked(api.getJson).mock.calls.filter(([path]) => path === '/api/admin/people')).toHaveLength(2)
  })

  it('wait for the person’s tag to be typed before deleting data', async () => {
    const page = await opened([PERSON])
    vi.mocked(api.postJson).mockResolvedValue({ status: 'pending' })
    await choose(page, 'p1p1p1', 'delete')
    const confirm = page.get('[data-test=confirm]')
    expect(confirm.attributes('disabled')).toBeDefined()
    await page.get('[data-test=typed]').setValue('p1p1p1')
    expect(confirm.attributes('disabled')).toBeUndefined()
    await confirm.trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/admin/people/p1/deletion')
  })

  it('offer a blocked person Unblock and delete sooner, never Undo', async () => {
    const page = await opened([BLOCKED])
    const row = page.get('[data-test=person-b1b1b1]')
    await row.get('[data-test=person-actions]').trigger('click')
    const offered = row.findAll('[data-test^=action-]').map((button) => button.attributes('data-test'))
    expect(offered).toEqual(['action-unblock', 'action-sooner'])
  })

  it('undo a pending deletion with a DELETE', async () => {
    const page = await opened([{ ...PERSON, delete_after: '2026-12-23T10:00:00Z', deletion_requested_by: 'admin' }])
    vi.mocked(api.deleteJson).mockResolvedValue({ status: 'cancelled' })
    await choose(page, 'p1p1p1', 'undo')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(api.deleteJson).toHaveBeenCalledWith('/api/admin/people/p1/deletion')
  })

  it('offer no Undo for a deletion the person asked for, and say why', async () => {
    const page = await opened([{ ...PERSON, delete_after: '2026-12-23T10:00:00Z', deletion_requested_by: 'person' }])
    const row = page.get('[data-test=person-p1p1p1]')
    await row.get('[data-test=person-actions]').trigger('click')
    const offered = row.findAll('[data-test^=action-]').map((button) => button.attributes('data-test'))
    expect(offered).toEqual(['action-freeze', 'action-testUser', 'action-block'])
    expect(row.find('[data-test=they-asked]').exists()).toBe(true)
  })

  it('say on the row why Ava refused', async () => {
    const page = await opened([PERSON])
    vi.mocked(api.postJson).mockRejectedValue(new api.ApiError(409, 'own account'))
    await choose(page, 'p1p1p1', 'block')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(page.get('[data-test=person-p1p1p1]').find('[role=alert]').exists()).toBe(true)
  })
})

describe('the blocked list', () => {
  it('shows how many are kept out', async () => {
    const page = await opened([PERSON])
    expect(page.get('[data-test=blocked-count]').text()).toContain('2')
  })

  it('removes the entry a typed id matches and says so', async () => {
    const page = await opened([PERSON])
    vi.mocked(api.postJson).mockResolvedValue({ removed: 1 })
    await page.get('[data-test=blocked-typed]').setValue(' +62 812 3456 7890 ')
    await page.get('[data-test=blocked-list] form').trigger('submit')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/admin/blocked-list/removals', { identifier: '+62 812 3456 7890' })
    expect(page.get('[data-test=blocked-list] [role=status]').text()).toContain('can sign up again')
  })

  it('says when nothing matches', async () => {
    const page = await opened([PERSON])
    vi.mocked(api.postJson).mockResolvedValue({ removed: 0 })
    await page.get('[data-test=blocked-typed]').setValue('999')
    await page.get('[data-test=blocked-list] form').trigger('submit')
    await flushPromises()
    expect(page.get('[data-test=blocked-list] [role=status]').text()).toContain('No entry')
  })
})
