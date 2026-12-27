// The web as someone sees it whose only chat is WhatsApp (D118): the pages name WhatsApp where
// they named Telegram, and promise nothing that comes only on Telegram.
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Component } from 'vue'
import AssetsAccountSection from '@/components/assets/AssetsAccountSection.vue'
import HomeEmpty from '@/components/home/HomeEmpty.vue'
import SetupScreen from '@/components/setup/SetupScreen.vue'
import * as api from '@/lib/api'
import { assetsState } from '@/lib/assets'
import { deletionState } from '@/lib/holdingDeletion'
import { mainChat } from '@/lib/person'
import { session } from '@/lib/session'
import type { Me } from '@/lib/types'
import AccountPage from '@/pages/AccountPage.vue'
import MorePage from '@/pages/MorePage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const ME: Me = { signed_in: true, status: 'approved', is_admin: false, bot_username: 'ava_bot', bot_id: '42' }
const ON_TELEGRAM: Me = { ...ME, has_telegram: true, has_only_whatsapp: false }
const ON_WHATSAPP: Me = { ...ME, has_telegram: false, has_only_whatsapp: true }
const BY_EMAIL: Me = { ...ME, has_telegram: false, has_only_whatsapp: false }
const SUMMARY = { is_enabled: true, at: '07:00' }
const DELETION = {
  count: 3,
  since: '2026-03-15',
  delete_after: '2027-01-15T05:00:00Z',
  would_delete_on: '2027-01-15',
}

const ANSWERS: Record<string, unknown> = {
  '/api/daily-summary': SUMMARY,
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(api.getJson).mockImplementation(async (path: string) => ANSWERS[path] ?? {})
})

afterEach(() => {
  deletionState.facts = null
})

async function shown(page: Component, me: Me) {
  session.me = me
  const view = mount(page, { global: { stubs: { teleport: true, RouterLink: RouterLinkStub } } })
  await flushPromises()
  return view
}

describe('the chat a page names', () => {
  it('is Telegram when the person has it, else WhatsApp, else none', () => {
    expect([ON_TELEGRAM, ON_WHATSAPP, BY_EMAIL].map(mainChat)).toEqual(['telegram', 'whatsapp', null])
  })

  it('on Account is WhatsApp, for the person and for the daily summary', async () => {
    const page = await shown(AccountPage, ON_WHATSAPP)
    expect(page.get('[data-test=account-chat]').text()).toBe('Connected through WhatsApp')
    expect(page.get('[data-test=summary-row]').text()).toContain('with your first message of the day')
    expect(page.find('[data-test=summary-time]').exists()).toBe(false)
    expect(page.find('[data-test=summary-switch]').exists()).toBe(true)
  })

  it('on Account stays Telegram for someone who has it, with the time to choose', async () => {
    const page = await shown(AccountPage, ON_TELEGRAM)
    expect(page.get('[data-test=account-chat]').text()).toBe('Connected through Telegram')
    expect(page.find('[data-test=summary-time]').exists()).toBe(true)
  })

  it('on Account is not named for an email account with no chat', async () => {
    const page = await shown(AccountPage, BY_EMAIL)
    expect(page.find('[data-test=account-chat]').exists()).toBe(false)
    expect(page.text()).not.toContain('through Telegram')
  })

  it('on More is WhatsApp', async () => {
    const page = await shown(MorePage, ON_WHATSAPP)
    expect(page.text()).toContain('Connected through WhatsApp')
    expect(page.text()).not.toContain('Telegram')
  })

  it('on an empty Home points to WhatsApp, and to the bot for someone with Telegram', async () => {
    const hint = async (me: Me) => (await shown(HomeEmpty, me)).get('[data-test=chat-hint]').text()
    expect(await hint(ON_WHATSAPP)).toContain('Using WhatsApp?')
    expect(await hint(ON_TELEGRAM)).toContain('@ava_bot')
  })
})

describe('what comes only on Telegram', () => {
  it('the first setup asks no summary time, and saves none', async () => {
    const page = await shown(SetupScreen, ON_WHATSAPP)
    expect(page.find('[data-test=setup-time]').exists()).toBe(false)
    vi.mocked(api.postJson).mockResolvedValue({})
    await page.get('[data-test=setup-save]').trigger('click')
    await flushPromises()
    const [, answers] = vi.mocked(api.postJson).mock.calls[0] ?? []
    expect(answers).toMatchObject({ is_summary_enabled: true })
    expect(answers).not.toHaveProperty('summary_at')
  })

  it.each([
    ['on Telegram', ON_TELEGRAM, 'reminds you on Telegram'],
    ['with a reply on WhatsApp', ON_WHATSAPP, 'write to Yosan on WhatsApp the day before'],
    ['nowhere by email', BY_EMAIL, null],
  ])('the reminder before holdings are deleted comes %s', async (_where, me, promise) => {
    assetsState.choice = { is_on: false } as typeof assetsState.choice
    deletionState.facts = DELETION
    const card = (await shown(AssetsAccountSection, me)).get('[data-test=assets-deletion-pending]')
    if (promise) expect(card.text()).toContain(promise)
    else expect(card.text()).not.toContain('remind')
    expect(card.text()).toContain('you can undo it')
  })
})
