// The app while an account is frozen for not paying (D160): one banner on every page but Paket,
// with the days and both ways on; Add and Ask stay in the menu and say why they are closed;
// every other page opens. A tab from before the freeze learns of it from the first refusal, and
// an approved payment read on Paket takes the banner away. The freeze a person asked for (D102)
// keeps its own words.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import App from '@/App.vue'
import * as api from '@/lib/api'
import { useChat } from '@/lib/chat'
import { failureMessage } from '@/lib/failure'
import { ownPlan, unpaidDays } from '@/lib/ownPlan'
import type { PlanToday } from '@/lib/plan'
import type { AnswerEvent, Me } from '@/lib/types'
import { createAvaRouter } from '@/router'
import { UNPAID, UNPAID_BUT_CHECKED, planToday, summaryWith, viewWith } from './planFixtures'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  ask: vi.fn(),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const BANNER = '[data-test=unpaid-banner]'
const CLOSED = '[data-test=unpaid-closed]'
const PAID = planToday('paid', '2027-06-30')

function serve(plan: PlanToday, me: Partial<Me> = {}): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/me') {
      return { signed_in: true, status: 'approved', plans: true, bot_username: 'ava_bot', bot_id: '42', ...me }
    }
    if (path === '/api/plan') return summaryWith(plan)
    if (path === '/api/plan/request') return viewWith(null)
    if (path === '/api/plan/payments') return { items: [], next: null }
    if (path === '/api/bell') return { notices: [], announcements: [], unread: 0 }
    if (path === '/api/businesses') return { businesses: [] }
    if (path === '/api/chat') return { messages: [] }
    return { entries: [], totals_minor_units: {}, is_truncated: false, since: '2026-01-01', months: [] }
  })
}

async function openAt(path: string, plan: PlanToday, me: Partial<Me> = {}) {
  serve(plan, me)
  const router = createAvaRouter(createMemoryHistory())
  await router.push(path)
  const app = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return { app, router }
}

beforeEach(() => {
  vi.clearAllMocks()
  Object.assign(ownPlan, { today: null, reminder: null })
})

describe('the banner', () => {
  it('names the days and leads to paying and to the data', async () => {
    const { app } = await openAt('/', UNPAID)
    expect(app.get(BANNER).text()).toContain('frozen since 4 Jan 2027')
    expect(app.get(BANNER).text()).toContain('deleted on 3 Feb 2027')
    expect(app.get(`${BANNER} [data-test=unpaid-pay]`).attributes('href')).toBe('/plan')
    expect(app.get(`${BANNER} [data-test=download-data]`).attributes('href')).toBe('/api/export')
  })

  it.each(['/', '/plan'])('on %s still says the account is deleted when no day can be named', async (path) => {
    const { app } = await openAt(path, { ...UNPAID, deleted_on: null })
    expect(app.text()).toContain('the account and all its data are deleted.')
  })

  it('is not there for anyone whose plan runs, or while plans are off', async () => {
    expect((await openAt('/', PAID)).app.find(BANNER).exists()).toBe(false)
    expect(unpaidDays(null)).toBeNull()
  })

  it.each(['/', '/add', '/ask'])('is gone, and %s open, while a proof is checked', async (path) => {
    const { app } = await openAt(path, UNPAID_BUT_CHECKED)
    expect(app.find(BANNER).exists()).toBe(false)
    expect(app.find(CLOSED).exists()).toBe(false)
  })

  it('is left out on Paket, whose first card says the same', async () => {
    const { app } = await openAt('/plan', UNPAID)
    expect(app.find(BANNER).exists()).toBe(false)
    expect(app.get('[data-test=plan-note]').text()).toContain('frozen since 4 Jan 2027')
  })

  it('goes once Paket reads that the payment was approved', async () => {
    const { app, router } = await openAt('/', UNPAID)
    serve(PAID)
    await router.push('/plan')
    await flushPromises()
    await vi.dynamicImportSettled()
    await flushPromises()
    await router.push('/')
    await flushPromises()
    expect(app.find(BANNER).exists()).toBe(false)
  })

  it('is not the banner of a freeze they asked for', async () => {
    const { app } = await openAt('/', PAID, { is_frozen: true })
    expect(app.find('[data-test=frozen-banner]').exists()).toBe(true)
    expect(app.find(BANNER).exists()).toBe(false)
  })
})

describe('the pages', () => {
  it.each(['/add', '/ask'])('%s stays open to say why nothing can be sent, with a way on', async (path) => {
    const { app, router } = await openAt(path, UNPAID)
    expect(router.currentRoute.value.path).toBe(path)
    expect(app.get(CLOSED).text()).toContain('doesn’t record or answer')
    expect(app.get('[data-test=unpaid-entries]').attributes('href')).toBe('/entries')
  })

  it.each(['/', '/entries', '/account'])('%s opens as always', async (path) => {
    const { app } = await openAt(path, UNPAID)
    expect(app.find(CLOSED).exists()).toBe(false)
    expect(app.find(BANNER).exists()).toBe(true)
  })
})

describe('a tab opened before the freeze', () => {
  beforeEach(() => {
    ownPlan.today = summaryWith(PAID)
    serve(UNPAID)
  })

  it('is told in words why saving was refused, and the banner catches up', async () => {
    expect(failureMessage(new api.ApiError(403, 'unpaid'))).toContain('because it isn’t paid for')
    await flushPromises()
    expect(unpaidDays(ownPlan.today)).toEqual({ frozenOn: '2027-01-04', deletedOn: '2027-02-03' })
  })

  async function* refusedAsUnpaid(): AsyncGenerator<AnswerEvent> {
    yield { status: 'refused', reason: 'unpaid' }
  }

  it('catches up when a question on Ask is refused', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
    vi.mocked(api.ask).mockResolvedValue(refusedAsUnpaid())
    await useChat(() => null).send('kopi bulan ini berapa?', [])
    await flushPromises()
    expect(ownPlan.today?.reason).toBe('unpaid')
  })

  it('catches up when the proof that kept it open was turned down', async () => {
    ownPlan.today = summaryWith(UNPAID_BUT_CHECKED)
    failureMessage(new api.ApiError(403, 'unpaid'))
    await flushPromises()
    expect(unpaidDays(ownPlan.today)).not.toBeNull()
  })

  it('reads the plan once, not at every refusal', async () => {
    failureMessage(new api.ApiError(403, 'unpaid'))
    await flushPromises()
    failureMessage(new api.ApiError(403, 'unpaid'))
    await flushPromises()
    expect(vi.mocked(api.getJson).mock.calls.filter(([path]) => path === '/api/plan')).toHaveLength(1)
  })
})
