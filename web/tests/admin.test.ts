// The admin console (boards AdminPhone, DesktopAdmin and their states): the businesses
// waiting (D79), deciding them, and the people already let in with the agreement version
// each accepted; a decision Ava couldn't take keeps its row with why and a retry; nothing
// shows a count before it has loaded.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { ApprovedPerson } from '@/lib/types'
import AdminView from '@/pages/AdminPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

beforeEach(() => vi.clearAllMocks())

const APPROVED: ApprovedPerson = {
  user_id: 'x',
  who: 'xxxxxx',
  joined_at: '2026-12-01T09:00:00Z',
  agreement_version: 4,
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

// The 7-day activity is the dashboard's extra; these tests serve none, as when it fails.
function serveAdmin(waiting: unknown, people: ApprovedPerson[] = []): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/admin/activity') throw new Error('no activity here')
    if (path === '/api/admin/blocked-list') return { count: 0 }
    return path === '/api/admin/people' ? { people, required_version: 5, grace_days: 3, block_grace_days: 7 } : waiting
  })
}

const WARUNG_WAITING = {
  businesses: [{ business_id: 'b1', name: 'Warung Budi', requested_at: '2026-12-04T10:00:00Z' }],
}
const NOTHING_WAITING = { businesses: [] }

describe('the admin console', () => {
  it('lists the businesses waiting and sends a decision', async () => {
    serveAdmin(WARUNG_WAITING)
    vi.mocked(api.postJson).mockResolvedValue({ status: 'decided' })
    const console = mount(AdminView)
    await flushPromises()
    expect(console.text()).toContain('Warung Budi')
    expect(console.text()).toContain('1 business')
    const approve = console.findAll('button').find((button) => button.text() === 'Approve')
    await approve?.trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/admin/approvals/businesses/b1', { approve: true })
    expect(console.emitted('decided')).toHaveLength(1)
  })

  it('shows no tabs for people or members, whom it no longer approves (D78, D79)', async () => {
    serveAdmin(NOTHING_WAITING)
    const console = mount(AdminView)
    await flushPromises()
    expect(console.text()).toContain('No businesses are waiting.')
    expect(console.text()).not.toContain('Members')
    expect(console.text()).not.toContain('join requests')
  })

  it('lists the people approved with the agreement version each accepted', async () => {
    serveAdmin(NOTHING_WAITING, [
      { ...APPROVED, user_id: 'a1', who: 'a1a1a1', is_you: true, display_name: 'Sample Admin', agreement_version: 4 },
      { ...APPROVED, user_id: 'c3', who: 'c3c3c3', agreement_version: 2 },
    ])
    const console = mount(AdminView)
    await flushPromises()
    const list = console.get('[data-test=approved-people]')
    expect(list.text()).toContain('Sample Admin')
    expect(list.text()).toContain('c3c3c3')
    expect(list.text()).toContain('Agreed to v2')
    expect(console.text()).toContain('People (2)')
  })

  it('shows the @username of someone whose agreement lets the admin see it', async () => {
    serveAdmin(NOTHING_WAITING, [
      { ...APPROVED, user_id: 'b2', who: 'b2b2b2', display_name: 'Budi', username: 'budi', agreement_version: 5 },
    ])
    const console = mount(AdminView)
    await flushPromises()
    expect(console.get('[data-test=approved-username]').text()).toBe('@budi')
  })
})

// Ava requires v5 (served above); later versions are corrections nobody has to accept (bug 117).
describe('who still owes the agreement', () => {
  async function versionShown(agreementVersion: number | null) {
    serveAdmin(NOTHING_WAITING, [{ ...APPROVED, agreement_version: agreementVersion }])
    const console = mount(AdminView)
    await flushPromises()
    return console.get('[data-test=agreement-version]')
  }

  it('is not someone who accepted the required version', async () => {
    expect((await versionShown(5)).classes()).not.toContain('font-bold')
  })

  it('is someone who accepted a version below the required one', async () => {
    expect((await versionShown(4)).classes()).toContain('font-bold')
  })

  it('is someone who accepted none', async () => {
    const shown = await versionShown(null)
    expect(shown.text()).toBe("Hasn't agreed")
    expect(shown.classes()).toContain('font-bold')
  })
})

describe('a decision Ava could not take', () => {
  it('keeps the row, says why, and offers to try again', async () => {
    serveAdmin(WARUNG_WAITING)
    vi.mocked(api.postJson).mockRejectedValue(new api.ApiError(503, 'overloaded'))
    const console = mount(AdminView)
    await flushPromises()
    await console.get('[data-test=approve]').trigger('click')
    await flushPromises()
    const row = console.get('[data-test=approval-failed]')
    expect(row.get('[role=alert]').text()).toContain('overloaded')
    expect(row.get('[data-test=approve]').text()).toBe('Try again')
  })
})

describe('before the lists arrive', () => {
  it('shows no count of approved people', () => {
    vi.mocked(api.getJson).mockReturnValue(new Promise(() => {}))
    const console = mount(AdminView)
    expect(console.text()).toContain('Approved')
    expect(console.text()).not.toContain('Approved (0)')
  })
})
