// The first setup after approval (D43): shown once to an approved person who hasn't answered
// it, every fixed choice a button, saved or skipped with one request. Saved, the answers show
// checked off (board SetupSuccess) before going in.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import App from '@/App.vue'
import SetupScreen from '@/components/setup/SetupScreen.vue'
import SetupSteps from '@/components/setup/SetupSteps.vue'
import { switchLang, takeOfferedLangs } from '@/i18n'
import * as api from '@/lib/api'
import { LANGS, savedLang } from '@/lib/preferences'
import { loadMe, session } from '@/lib/session'
import type { Me } from '@/lib/types'
import { createAvaRouter } from '@/router'

// Japanese switched on for these tests: it is off, not deleted (D154), and they keep it
// working for the day it comes back.
beforeEach(() => takeOfferedLangs(LANGS, 'en'))

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const APPROVED = { signed_in: true, status: 'approved', is_admin: false, home_currency: 'IDR' } satisfies Partial<Me>
const WAITING_FOR_SETUP: Me = { bot_username: null, bot_id: null, ...APPROVED, needs_setup: true }

function answering(me: Partial<Me>): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
    if (path === '/api/businesses') return { businesses: [] }
    return { entries: [], totals_minor_units: {}, is_truncated: false, since: '2026-01-01', months: [] }
  })
}

async function openApp(me: Partial<Me>) {
  answering(me)
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const app = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  return app
}

function pick(screen: ReturnType<typeof mount>, group: string, label: string): Promise<void> {
  const choice = screen
    .get(`[data-test=${group}]`)
    .findAll('[role=radio]')
    .find((radio) => radio.text() === label)
  if (!choice) throw new Error(`no ${label} in ${group}`)
  return choice.trigger('click')
}

beforeEach(() => vi.clearAllMocks())
afterEach(() => {
  switchLang('en') // the other tests read English (setup.ts)
  window.localStorage.clear()
})

describe('the first setup', () => {
  it('is shown to an approved person who has not answered it, instead of the pages', async () => {
    const app = await openApp({ ...APPROVED, needs_setup: true })
    expect(app.find('[data-test=setup]').exists()).toBe(true)
    expect(app.find('nav').exists()).toBe(false)
  })

  // Leaving for "What is Yosan?" mid setup would lose the choices made (bug 95).
  it('has no "What is Yosan?" in its foot', async () => {
    const app = await openApp({ ...APPROVED, needs_setup: true })
    expect(app.find('[data-test=about-link]').exists()).toBe(false)
  })

  it('is not shown once answered', async () => {
    const app = await openApp({ ...APPROVED, needs_setup: false })
    expect(app.find('[data-test=setup]').exists()).toBe(false)
  })

  it('saves every choice made with the buttons and the time', async () => {
    session.me = WAITING_FOR_SETUP
    vi.mocked(api.postJson).mockResolvedValue({ status: 'set_up' })
    const screen = mount(SetupScreen)
    await pick(screen, 'setup-currency', 'Yen (¥)')
    await pick(screen, 'setup-zone', 'JST')
    await screen.get('[data-test=setup-time]').setValue('21:30')
    await screen.get('[data-test=setup-save]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/setup', {
      language: 'en',
      home_currency: 'JPY',
      is_summary_enabled: true,
      summary_at: '21:30',
      time_zone: 'JST',
    })
  })

  it('switches the page to a language picked there at once', async () => {
    session.me = WAITING_FOR_SETUP
    const screen = mount(SetupScreen)
    await pick(screen, 'setup-language', '日本語')
    expect(screen.text()).toContain('Yosan の設定')
  })

  it('later sends no answers, so the defaults stay', async () => {
    session.me = WAITING_FOR_SETUP
    vi.mocked(api.postJson).mockResolvedValue({ status: 'set_up' })
    const screen = mount(SetupScreen)
    await screen.get('[data-test=setup-later]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/setup', {})
    expect(screen.emitted('done')).toHaveLength(1)
  })

  it('a language chosen on Telegram is used here unless this browser has its own', async () => {
    answering({ ...APPROVED, language: 'ja' })
    await loadMe()
    expect(savedLang()).toBe('ja')
    switchLang('id') // this browser's own choice
    answering({ ...APPROVED, language: 'ja' })
    await loadMe()
    expect(savedLang()).toBe('id')
  })
})

async function savedSetup() {
  session.me = WAITING_FOR_SETUP
  vi.mocked(api.postJson).mockResolvedValue({ status: 'set_up' })
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const screen = mount(SetupScreen, { global: { plugins: [router] } })
  await pick(screen, 'setup-currency', 'Yen (¥)')
  await screen.get('[data-test=setup-time]').setValue('21:30')
  await screen.get('[data-test=setup-save]').trigger('click')
  await flushPromises()
  return { screen, router }
}

describe('setup, saved', () => {
  it('shows each answer checked off, as saved', async () => {
    const { screen } = await savedSetup()
    const rows = screen.get('[data-test=setup-done]').findAll('li')
    expect(rows.map((row) => row.text())).toEqual([
      'LanguageEnglish',
      'Currency you spend inYen (¥)',
      'Daily summaryOn · 21:30',
      'Time zoneWIB',
    ])
  })

  it('stays until the person opens Yosan', async () => {
    const { screen } = await savedSetup()
    expect(screen.emitted('done')).toBeUndefined()
    await screen.get('[data-test=setup-open]').trigger('click')
    expect(screen.emitted('done')).toHaveLength(1)
  })

  it('goes in at the page of a first step picked there', async () => {
    const { screen, router } = await savedSetup()
    await screen.get('[data-test=setup-step-3]').trigger('click')
    await vi.dynamicImportSettled() // the page loads on demand before the route changes
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/ask')
    expect(screen.emitted('done')).toHaveLength(1)
  })

  it('checks off Atur Yosan in the steps', async () => {
    const { screen } = await savedSetup()
    expect(screen.findComponent(SetupSteps).find('[data-test=setup-step-done]').exists()).toBe(true)
  })

  it('stays on the form when the answers were not saved', async () => {
    session.me = WAITING_FOR_SETUP
    vi.mocked(api.postJson).mockRejectedValue(new Error('offline'))
    const screen = mount(SetupScreen)
    await screen.get('[data-test=setup-save]').trigger('click')
    await flushPromises()
    expect(screen.find('[data-test=setup]').exists()).toBe(true)
    expect(screen.find('[role=alert]').exists()).toBe(true)
  })
})

describe('the way in', () => {
  it('marks Atur Yosan as the step at hand, after sign-in, the terms and the username', () => {
    const steps = mount(SetupSteps).findAll('li:not([aria-hidden])')
    expect(steps.map((step) => step.text())).toEqual(['Sign in', 'Terms', 'Username', '4Set up Yosan'])
    expect(steps[3]!.attributes('aria-current')).toBe('step')
  })

  // The username comes before the setup (D144): its screen shows the setup still to come.
  it('on the username screen marks the username at hand and the setup still to come', () => {
    const steps = mount(SetupSteps, { props: { at: 'username' } }).findAll('li:not([aria-hidden])')
    expect(steps[2]!.attributes('aria-current')).toBe('step')
    expect(steps[3]!.attributes('data-test')).toBe('setup-step-later')
  })
})
