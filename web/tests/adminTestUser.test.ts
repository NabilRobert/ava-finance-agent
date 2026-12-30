// The admin makes someone a test user, or ends it (D161), from their row's menu: one of the
// two is offered, each asks first and says what it does, and a blocked person has neither.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { actionsFor } from '@/lib/adminPeople'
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

const PATH = '/api/admin/people/p1/test-user'
const PERSON = personWith()
const TEST_USER = personWith({ is_test_user: true })

// The list as Ava answers it first, then as it is after the action.
async function opened(before: ApprovedPerson, after = before): Promise<VueWrapper> {
  const lists = [before, after]
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/admin/activity') throw new Error('no activity here')
    if (path === '/api/admin/blocked-list') return { count: 0 }
    if (path !== '/api/admin/people') return { businesses: [] }
    return { people: [lists.shift() ?? after], required_version: 5, grace_days: 3, block_grace_days: 7 }
  })
  const page = mount(AdminView)
  await flushPromises()
  return page
}

async function choose(page: VueWrapper, action: string): Promise<void> {
  await page.get('[data-test=person-actions]').trigger('click')
  await page.get(`[data-test=action-${action}]`).trigger('click')
}

async function confirm(page: VueWrapper): Promise<void> {
  await page.get('[data-test=confirm]').trigger('click')
  await flushPromises()
}

const isMarked = (page: VueWrapper): boolean => page.find('[data-test=test-user-badge]').exists()

describe('a test user, made and ended by the admin', () => {
  it('asks before making one, then sends it and marks the row', async () => {
    const page = await opened(PERSON, TEST_USER)
    await choose(page, 'testUser')
    expect(page.get('[data-test=confirm-box]').text()).toContain('Yosan is free for them')
    expect(api.postJson).not.toHaveBeenCalled()
    await confirm(page)
    expect(api.postJson).toHaveBeenCalledWith(PATH)
    expect(isMarked(page)).toBe(true)
  })

  it('says the account can be frozen before ending it, then sends it and unmarks the row', async () => {
    const page = await opened(TEST_USER, PERSON)
    await choose(page, 'endTestUser')
    expect(page.get('[data-test=confirm-box]').text()).toContain('can be frozen at once')
    expect(api.deleteJson).not.toHaveBeenCalled()
    await confirm(page)
    expect(api.deleteJson).toHaveBeenCalledWith(PATH)
    expect(isMarked(page)).toBe(false)
  })

  it('offers only the one that fits, also while a deletion is pending', () => {
    const pending = { delete_after: '2026-12-23T10:00:00Z', deletion_requested_by: 'admin' } as const
    const theirOwn = { ...pending, deletion_requested_by: 'person' } as const
    for (const changes of [{}, pending, theirOwn]) {
      const offered = actionsFor(personWith(changes))
      const offeredToTestUser = actionsFor(personWith({ ...changes, is_test_user: true }))
      expect(offered.filter((action) => /testUser/i.test(action))).toEqual(['testUser'])
      expect(offeredToTestUser.filter((action) => /testUser/i.test(action))).toEqual(['endTestUser'])
    }
  })

  it('offers neither for a blocked person or the admin', () => {
    expect(actionsFor(personWith({ status: 'blocked', is_test_user: true }))).toEqual(['unblock', 'sooner'])
    expect(actionsFor(personWith({ is_you: true, is_test_user: true }))).toEqual([])
  })
})
