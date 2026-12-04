import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import App from '@/App.vue'
import type { Me } from '@/lib/types'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

function signedIn(me: Partial<Me>): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
    if (path === '/api/businesses') return { businesses: [] }
    if (path === '/api/admin/approvals') return { users: [], businesses: [], members: [] }
    return { entries: [], totals_minor_units: {}, is_truncated: false, since: '2026-01-01', months: [] }
  })
}

async function tabsOf(me: Partial<Me>): Promise<string[]> {
  signedIn(me)
  const app = mount(App)
  await flushPromises()
  return app.findAll('nav button').map((button) => button.text())
}

beforeEach(() => vi.clearAllMocks())

describe('what a visitor sees', () => {
  it('signed out: the Telegram sign-in', async () => {
    signedIn({ signed_in: false })
    const app = mount(App)
    await flushPromises()
    expect(app.text()).toContain('Sign in with Telegram')
  })

  it('waiting for approval: a note and nothing else', async () => {
    expect(await tabsOf({ signed_in: true, status: 'pending', is_admin: false })).toEqual([])
  })

  it('approved: their tabs, without the admin console', async () => {
    const tabs = await tabsOf({ signed_in: true, status: 'approved', is_admin: false })
    expect(tabs).toEqual(['Entries', 'Ask', 'Businesses', 'Account'])
  })

  it('the admin, even while waiting: the console, to approve themselves', async () => {
    expect(await tabsOf({ signed_in: true, status: 'pending', is_admin: true })).toEqual(['Admin'])
  })
})
