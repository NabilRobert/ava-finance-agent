import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as api from '@/lib/api'
import { switchLang } from '@/i18n'
import App from '@/App.vue'
import { createAvaRouter } from '@/router'
import type { Me } from '@/lib/types'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

// Proses Yosan with nothing in it: the Admin page reads the last 7 days on a desktop.
const QUIET_WEEK = {
  since: '2026-12-02T00:00:00Z',
  monthly_budget_usd: 5,
  summary: {
    requests: [],
    refusals: {},
    cost_microusd: 0,
    spent_this_month_microusd: 0,
    answer_median_ms: null,
    cache_hits: 0,
    asks: 0,
    grades: [],
    feedback: {},
  },
  requests: [],
  people: [],
  traces_url: null,
}

function signedIn(me: Partial<Me>): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
    if (path === '/api/businesses') return { businesses: [] }
    if (path === '/api/admin/approvals') return { businesses: [] }
    if (path === '/api/admin/people') return { people: [], required_version: 5 }
    if (path === '/api/admin/activity') return QUIET_WEEK
    return { entries: [], totals_minor_units: {}, is_truncated: false, since: '2026-01-01', months: [] }
  })
}

async function open(me: Partial<Me>, path = '/') {
  signedIn(me)
  return mountedAt(path)
}

// The app at `path`, with Yosan's answers as the test has mocked them.
async function mountedAt(path: string) {
  const router = createAvaRouter(createMemoryHistory())
  await router.push(path)
  const app = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  await vi.dynamicImportSettled() // pages load on demand; a redirect waits for its page
  await flushPromises()
  return { app, router }
}

function sidebarOf(app: Awaited<ReturnType<typeof open>>['app']): string[] {
  return (
    app
      .findAll('nav[aria-label="Pages"]')[0]
      ?.findAll('a')
      .map((link) => link.text()) ?? []
  )
}

beforeEach(() => vi.clearAllMocks())

describe('what a visitor sees', () => {
  it('signed out: the Telegram sign-in', async () => {
    const { app } = await open({ signed_in: false })
    expect(app.text()).toContain('Sign in with Telegram')
  })

  it('signed out with email sign-in on: the email form leads', async () => {
    window.turnstile = { render: () => 'widget', reset: () => undefined, remove: () => undefined }
    const { app } = await open({ signed_in: false, email_signin: true, turnstile_site_key: 'site-key' })
    expect(app.find('[data-test=email-start]').exists()).toBe(true)
    delete window.turnstile
  })

  it('signed out with email sign-in off: no email form, whatever the key', async () => {
    const { app } = await open({ signed_in: false, email_signin: false, turnstile_site_key: 'site-key' })
    expect(app.find('[data-test=email-start]').exists()).toBe(false)
  })

  it('an email sign-up with no chat yet: Connect Telegram instead of waiting', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ url: 'https://t.me/ava_bot?start=connect_abc', minutes: 5 })
    const { app } = await open({ signed_in: true, status: 'pending', is_admin: false, has_telegram: false })
    expect(app.find('[data-test="connect-telegram"]').exists()).toBe(true)
    expect(app.find('[data-test="waiting"]').exists()).toBe(false)
  })

  it('waiting for approval: a note and no pages', async () => {
    const { app } = await open({ signed_in: true, status: 'pending', is_admin: false })
    expect(app.find('[data-test="waiting"]').exists()).toBe(true)
    expect(app.find('nav').exists()).toBe(false)
  })

  it('approved: their Telegram name in the greeting and at the sidebar foot', async () => {
    const { app } = await open({
      signed_in: true,
      status: 'approved',
      display_name: 'Rina Wulandari',
      username: 'rinawu',
    })
    expect(app.get('h1').text()).toMatch(/, Rina$/)
    expect(app.get('[data-test=sidebar-person]').text()).toBe('RWRina Wulandari@rinawu')
  })

  it('the sidebar signs out and goes back to sign-in', async () => {
    const { app } = await open({ signed_in: true, status: 'approved' })
    signedIn({ signed_in: false })
    await app.get('[data-test=sidebar-sign-out]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/logout')
    expect(app.find('[data-test=sidebar-sign-out]').exists()).toBe(false)
  })

  it('approved without a known name: the greeting alone', async () => {
    const { app } = await open({ signed_in: true, status: 'approved' })
    expect(app.get('h1').text()).not.toContain(',')
    expect(app.find('[data-test=sidebar-person]').exists()).toBe(false)
  })

  it('approved: their pages, without the admin console', async () => {
    const { app } = await open({ signed_in: true, status: 'approved', is_admin: false })
    expect(sidebarOf(app)).toEqual([
      'Home',
      'Entries',
      'Add',
      'Ask',
      'Insights',
      'Google Sheet',
      'Businesses',
      'Account',
    ])
  })

  it('approved, nothing noted yet: a welcome with first steps', async () => {
    const { app } = await open({ signed_in: true, status: 'approved', is_admin: false })
    expect(app.text()).toContain('Start here')
  })

  it('approved, on a phone: Ask as the big middle button, and Insights in the bottom bar', async () => {
    const { app } = await open({ signed_in: true, status: 'approved', is_admin: false })
    const bar = app.findAll('nav[aria-label="Pages"]')[1]
    expect(bar?.findAll('a').map((link) => link.attributes('aria-label'))).toEqual([
      'Home',
      'Entries',
      'Ask',
      'Insights',
      'More',
    ])
    expect(bar?.get('[data-test=raised-ask]').attributes('href')).toBe('/ask')
  })

  it('the admin, even while waiting: the console, Yosan at work, Pembayaran and Pengumuman', async () => {
    const { app, router } = await open({ signed_in: true, status: 'pending', is_admin: true })
    expect(sidebarOf(app)).toEqual(['Admin', 'Yosan at work', 'Payments', 'Announcements'])
    expect(router.currentRoute.value.path).toBe('/admin')
  })

  it('signed in already: a bot link’s token is taken off the address bar', async () => {
    const { router } = await open(
      { signed_in: true, status: 'approved', is_admin: false },
      '/#signin=abcDEF123_-abcDEF123_-abcDEF12',
    )
    expect(router.currentRoute.value.hash).toBe('')
  })

  it('a non-admin who opens the console is sent home', async () => {
    const { router } = await open({ signed_in: true, status: 'approved', is_admin: false }, '/admin')
    expect(router.currentRoute.value.path).toBe('/')
  })
})

describe('while a deletion is pending', () => {
  const PENDING: Partial<Me> = { signed_in: true, status: 'approved', delete_after: '2026-12-12T05:00:00Z' }

  it('sends every page to Account, where the undo is', async () => {
    const { router } = await open(PENDING, '/entries')
    expect(router.currentRoute.value.name).toBe('account')
  })

  // The code email's "Report it" (D97) is for anyone, so a code nobody asked for can still be reported.
  it('keeps the report page open', async () => {
    const { router } = await open(PENDING, '/report')
    expect(router.currentRoute.value.name).toBe('report')
  })

  it('does not ask for the businesses, which Yosan refuses meanwhile', async () => {
    await open(PENDING)
    expect(vi.mocked(api.getJson).mock.calls.map(([path]) => path)).not.toContain('/api/businesses')
  })
})

describe('when Yosan cannot be reached', () => {
  it('says so, and "Coba lagi" tries again', async () => {
    signedIn({ signed_in: false })
    const answer = vi.mocked(api.getJson).getMockImplementation()!
    let isFirstLook = true
    vi.mocked(api.getJson).mockImplementation(async (path: string) => {
      if (path !== '/api/me' || !isFirstLook) return answer(path)
      isFirstLook = false
      throw new TypeError('Failed to fetch')
    })
    const router = createAvaRouter(createMemoryHistory())
    await router.push('/')
    const app = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    expect(app.text()).toContain("can't be reached")
    await app.get('[role=alert] button').trigger('click')
    await flushPromises()
    expect(app.text()).toContain('Sign in with Telegram')
  })
})

// The sign-in code email's "What is Yosan?" links to /about, so it opens for anyone.
describe('the About page, /about', () => {
  afterEach(() => switchLang('en')) // the other tests read English (setup.ts)

  it('opens signed out, with the way in and the terms', async () => {
    const { app } = await open({ signed_in: false }, '/about')
    expect(app.find('[data-test=public-about]').exists()).toBe(true)
    expect(app.text()).not.toContain('Sign in with Telegram')
    expect(app.get('[data-test=about-way-in]').text()).toBe('Sign in')
    expect(app.get('[data-test=about-way-in]').attributes('href')).toBe('/')
    expect(app.find('a[href="/terms"]').exists()).toBe(true)
    expect(app.find('[data-test=about-link]').exists()).toBe(false) // no link to the page it's on
  })

  it.each([
    ['id', 'Apa itu Yosan?'],
    ['en', 'What is Yosan?'],
    ['ja', 'Yosan とは？'],
  ] as const)('signed out, in %s, asks the email link’s question', async (lang, question) => {
    switchLang(lang)
    const { app } = await open({ signed_in: false }, '/about')
    expect(app.get('[data-test=public-about]').text()).toContain(question)
  })

  it('opens while Yosan is out of reach: it needs nothing from the server', async () => {
    vi.mocked(api.getJson).mockRejectedValue(new Error('offline'))
    const router = createAvaRouter(createMemoryHistory())
    await router.push('/about')
    const app = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    expect(app.find('[data-test=public-about]').exists()).toBe(true)
  })

  // /api/whatsapp/chat needs no database, so it can answer while /api/me can't; the visitor
  // may be signed in, and a WhatsApp no account knows would open a second account.
  it('offers no Chat on WhatsApp while it is not known who is visiting', async () => {
    vi.mocked(api.getJson).mockImplementation(async (path: string) => {
      if (path === '/api/me') throw new api.ApiError(503, 'unavailable')
      return { is_on: true, chat_link: 'https://wa.me/628000000001' }
    })
    const { app } = await mountedAt('/about')
    expect(app.find('[data-test=public-about]').exists()).toBe(true)
    expect(app.find('[data-test=chat-on-whatsapp]').exists()).toBe(false)
  })

  it('waiting for approval: the public page, whose button opens Yosan', async () => {
    const { app } = await open({ signed_in: true, status: 'pending', is_admin: false }, '/about')
    expect(app.get('[data-test=about-way-in]').text()).toBe('Open Yosan')
  })

  it('signed in with pages: the About inside the app', async () => {
    const { app } = await open({ signed_in: true, status: 'approved' }, '/about')
    expect(app.find('[data-test=public-about]').exists()).toBe(false)
    expect(sidebarOf(app)).toContain('Home')
    expect(app.text()).toContain('Yosan’s promises')
  })
})
