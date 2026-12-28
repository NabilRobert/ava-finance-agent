// The Yosan username screen (D144): after the agreement and before the first setup, filled
// with a free suggestion, checked as it's typed, and never shutting anyone out.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import App from '@/App.vue'
import * as api from '@/lib/api'
import { CHECK_PAUSE_MS, type CheckedName, type SavedName } from '@/lib/usernames'
import type { Me } from '@/lib/types'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const APPROVED = { signed_in: true, status: 'approved', is_admin: false, home_currency: 'IDR' } satisfies Partial<Me>
const ASKED = { ...APPROVED, needs_username: true, yosan_username: null } satisfies Partial<Me>
const STATE = { username: null, suggestion: 'citra2', changes_left: 3, next_change_on: null }
const FREE: CheckedName = { outcome: 'free', problem: null, suggestion: null }
const SET: SavedName = { outcome: 'set', username: 'citra2', problem: null, suggestion: null, next_change_on: null }

let me: Partial<Me> = ASKED
let checkAnswer: (name: string) => Promise<CheckedName> = async () => FREE

function answering(): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string, query?: Record<string, unknown>) => {
    if (path === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
    if (path === '/api/username') return STATE
    if (path === '/api/username/check') return checkAnswer(String(query?.name))
    if (path === '/api/businesses') return { businesses: [] }
    return { entries: [], totals_minor_units: {}, is_truncated: false, since: '2026-01-01', months: [] }
  })
}

function saving(answer: () => Promise<SavedName>): void {
  vi.mocked(api.postJson).mockImplementation(async (path: string) => {
    if (path === '/api/username') {
      const saved = await answer()
      me = { ...APPROVED, needs_username: false, yosan_username: saved.username }
      return saved
    }
    return {}
  })
}

async function openApp() {
  answering()
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const app = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  return app
}

async function typed(app: ReturnType<typeof mount>, name: string): Promise<void> {
  await app.get('[data-test=username-input]').setValue(name)
  await vi.advanceTimersByTimeAsync(CHECK_PAUSE_MS)
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers({ shouldAdvanceTime: true })
  me = ASKED
  checkAnswer = async () => FREE
  saving(async () => SET)
})
afterEach(() => {
  vi.useRealTimers()
  window.localStorage.clear()
})

describe('the username screen', () => {
  it('comes before the first setup, filled with a free suggestion', async () => {
    const app = await openApp()
    expect(app.find('[data-test=setup]').exists()).toBe(false)
    expect((app.get('[data-test=username-input]').element as HTMLInputElement).value).toBe('citra2')
  })

  it('is not shown to someone who already has one', async () => {
    me = { ...APPROVED, needs_username: false, yosan_username: 'citra', needs_setup: true }
    const app = await openApp()
    expect(app.find('[data-test=username]').exists()).toBe(false)
    expect(app.find('[data-test=setup]').exists()).toBe(true)
  })

  it('leaves someone whose deletion waits free to reach Akun and undo it', async () => {
    me = { ...ASKED, delete_after: '2027-01-10T00:00:00Z' }
    const app = await openApp()
    expect(app.find('[data-test=username]').exists()).toBe(false)
  })

  it('saving goes on to the first setup', async () => {
    me = { ...ASKED, needs_setup: true }
    const app = await openApp()
    await app.get('[data-test=username]').trigger('submit')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/username', { username: 'citra2' })
    expect(app.find('[data-test=username]').exists()).toBe(false)
  })

  it('a taken name offers a free one that fills the box with a tap', async () => {
    checkAnswer = async () => ({ outcome: 'taken', problem: null, suggestion: 'citra3' })
    const app = await openApp()
    await typed(app, 'citra')
    const field = app.get('[data-test=username-field]').text()
    expect(field).toContain('Taken.')
    expect(field.split('citra3')).toHaveLength(2) // the free name is said once, on its link
    await app.get('[data-test=username-use-suggestion]').trigger('click')
    expect((app.get('[data-test=username-input]').element as HTMLInputElement).value).toBe('citra3')
  })

  it('a name breaking a rule says which rule', async () => {
    checkAnswer = async () => ({ outcome: 'invalid', problem: 'not_a_letter_first', suggestion: 'orang2' })
    const app = await openApp()
    await typed(app, '1citra')
    expect(app.text()).toContain('Start with a letter.')
    expect(app.find('[data-test=username-use-suggestion]').exists()).toBe(false)
  })

  it('a slow answer for an older name never overwrites the newer one', async () => {
    let answerOld: (checked: CheckedName) => void = () => undefined
    checkAnswer = (name) => (name === 'cit' ? new Promise((resolve) => (answerOld = resolve)) : Promise.resolve(FREE))
    const app = await openApp()
    await typed(app, 'cit')
    await typed(app, 'citra')
    answerOld({ outcome: 'taken', problem: null, suggestion: 'cit2' })
    await flushPromises()
    expect(app.text()).toContain('Available')
    expect(app.text()).not.toContain('Taken')
  })

  it('a name taken at the moment of saving stays on the screen with a free one', async () => {
    saving(async () => ({ ...SET, outcome: 'taken', username: null, suggestion: 'citra3' }))
    const app = await openApp()
    await app.get('[data-test=username]').trigger('submit')
    await flushPromises()
    expect(app.find('[data-test=username]').exists()).toBe(true)
    expect(app.get('[data-test=username-use-suggestion]').text()).toBe('Use citra3')
  })

  it('typing again clears the refused save and shows the new check', async () => {
    saving(async () => ({ ...SET, outcome: 'taken', username: null, suggestion: 'citra3' }))
    const app = await openApp()
    await app.get('[data-test=username]').trigger('submit')
    await flushPromises()
    await typed(app, 'citra9')
    expect(app.find('[data-test=username-use-suggestion]').exists()).toBe(false)
    expect(app.get('[data-test=username-field]').text()).toContain('Available')
  })

  it('opens Yosan anyway when the suggestion cannot load', async () => {
    vi.mocked(api.getJson).mockImplementation(async (path: string) => {
      if (path === '/api/username') throw new api.ApiError(502, 'unreachable')
      if (path === '/api/me') return { bot_username: 'ava_bot', bot_id: '42', ...me }
      if (path === '/api/businesses') return { businesses: [] }
      return { entries: [], totals_minor_units: {}, is_truncated: false, since: '2026-01-01', months: [] }
    })
    const router = createAvaRouter(createMemoryHistory())
    await router.push('/')
    const app = mount(App, { global: { plugins: [router] } })
    await flushPromises()
    expect(app.find('[data-test=username]').exists()).toBe(false)
  })

  it('opens Yosan anyway when the save gets no answer', async () => {
    saving(async () => {
      throw new api.ApiError(502, 'unreachable')
    })
    const app = await openApp()
    await app.get('[data-test=username]').trigger('submit')
    await flushPromises()
    expect(app.find('[data-test=username]').exists()).toBe(false)
  })

  it('too many tries on a save says so and keeps the typed name on the screen', async () => {
    saving(async () => {
      throw new api.ApiError(429, 'too_many_tries')
    })
    const app = await openApp()
    await typed(app, 'citra7')
    await app.get('[data-test=username]').trigger('submit')
    await flushPromises()
    expect(app.find('[data-test=username]').exists()).toBe(true)
    expect(app.get('[data-test=username-field]').text()).toContain('Too many tries.')
    expect((app.get('[data-test=username-input]').element as HTMLInputElement).value).toBe('citra7')
  })

  it('too many checks says so instead of saying nothing', async () => {
    checkAnswer = async () => {
      throw new api.ApiError(429, 'too_many_tries')
    }
    const app = await openApp()
    await typed(app, 'citra7')
    expect(app.get('[data-test=username-field]').text()).toContain('Too many tries.')
  })

  it('has a way out: signing out', async () => {
    const app = await openApp()
    await app.get('[data-test=username-sign-out]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/logout')
  })
})
