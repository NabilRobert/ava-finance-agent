import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { dollars, duration, type Activity } from '@/lib/activity'
import ActivityPage from '@/pages/ActivityPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

const ACTIVITY: Activity = {
  since: '2026-12-05T12:00:00Z',
  monthly_budget_usd: 3,
  traces_url: 'http://viewer:16686',
  summary: {
    requests: [
      { kind: 'ask', status: 'succeeded', count: 3 },
      { kind: 'ask', status: 'failed', count: 1 },
    ],
    refusals: {},
    cost_microusd: 4200,
    spent_this_month_microusd: 4200,
    answer_median_ms: 2400,
    cache_hits: 1,
    asks: 4,
    grades: [{ grader: 'numbers_from_tools', graded: 4, passed: 3, average_score: null }],
    feedback: { up: 2 },
  },
  ai_share: { groups: [], drafts: 0, drafts_with_ai: 0, plan_questions: null },
  people: [],
  requests: [
    {
      request_id: 'r1',
      kind: 'ask',
      status: 'failed',
      refusal_reason: null,
      cache_hit: false,
      started_at: '2026-12-06T09:12:00Z',
      latency_ms: 2600,
      trace_id: 'a'.repeat(32),
      who: '3f2a6c',
      for_business: false,
      ai_group: null,
      channel: 'telegram',
      steps: [
        {
          step_id: 's1',
          step_kind: 'generate',
          attempt: 1,
          status: 'succeeded',
          error_type: null,
          latency_ms: 2300,
          input_tokens: 812,
          output_tokens: 40,
          model: 'gpt-5.4-mini',
          estimated_cost_microusd: 1200,
        },
      ],
      grades: [{ grader: 'numbers_from_tools', graded_by: 'rule', passed: false, score: null }],
    },
  ],
}

beforeEach(() => vi.clearAllMocks())

describe('the activity dashboard', () => {
  it('lists each request with its grades, leaving the week in numbers to the admin page', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ACTIVITY)
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(api.getJson).toHaveBeenCalledWith('/api/admin/activity', {
      hours: 24,
      kind: '',
      channel: '',
      only_problems: '',
      only_ai: '',
      user_id: '',
      request_id: '',
      category: '',
    })
    expect(page.find('[data-test=activity-stats]').exists()).toBe(false)
    expect(page.get('[data-test=request-row]').text()).toContain('Figures from entries')
  })

  it('names an asset request and a draft that still waits, rather than showing their keys', async () => {
    const waiting = { ...ACTIVITY.requests[0]!, kind: 'holding_draft', details: { outcome: 'pending' } }
    vi.mocked(api.getJson).mockResolvedValue({ ...ACTIVITY, requests: [waiting] })
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(page.get('[data-test=request-row]').text()).toContain('Asset draft')
    expect(page.get('[data-test=request-panel]').text()).toContain('Waiting')
  })

  it('links to the Logs page, which reaches past the week (D101)', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ACTIVITY)
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(page.find('[data-test=logs-link]').exists()).toBe(true)
  })

  it('shows the first request in full, with its steps and a link to its trace', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ACTIVITY)
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    const steps = page.get('[data-test=request-panel] [data-test=request-steps]')
    expect(steps.text()).toContain('gpt-5.4-mini')
    expect(steps.get('a').attributes('href')).toBe(`http://viewer:16686/trace/${'a'.repeat(32)}`)
  })

  it('asks for problems only when the switch is on', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ACTIVITY)
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    await page.get('[role=switch]').trigger('click')
    await flushPromises()
    expect(api.getJson).toHaveBeenLastCalledWith('/api/admin/activity', {
      hours: 24,
      kind: '',
      channel: '',
      only_problems: 'true',
      only_ai: '',
      user_id: '',
      request_id: '',
      category: '',
    })
  })
})

describe('how the dashboard writes numbers', () => {
  it('keeps the digits of a small spend and writes seconds the way people read them', () => {
    expect(dollars(4200)).toBe('$0.0042')
    expect(dollars(1_250_000)).toBe('$1.25')
    expect(duration(2400, 'id')).toBe('2,4 dtk')
    expect(duration(380, 'en')).toBe('380 ms')
  })

  it("shows a person's @username beside their name in the list", async () => {
    const person = { user_id: 'u5', display_name: 'Sari', username: 'sari', can_fix: true }
    const requests = ACTIVITY.requests.map((request) => ({ ...request, person }))
    vi.mocked(api.getJson).mockResolvedValue({ ...ACTIVITY, requests })
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(page.get('[data-test=request-handle]').text()).toBe('@sari')
  })

  it('asks for one person and one category when they are picked', async () => {
    const sari = { user_id: 'a9617e34-5f54-4321-b38d-c55671e8d972', display_name: 'Sari', username: 'sari' }
    const people = [
      { who: 'a9617e', user_id: sari.user_id, person: sari, requests: 2, saved: 1, refused: 0, failed: 0 },
      {
        who: 'ffeedd',
        user_id: 'ffeedd00-0000-0000-0000-000000000000',
        person: null,
        requests: 1,
        saved: 0,
        refused: 0,
        failed: 0,
      },
    ]
    vi.mocked(api.getJson).mockResolvedValue({ ...ACTIVITY, people })
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    await pick(page, 'Person', 'Sari')
    await pick(page, 'Category', 'Hiburan')
    expect(api.getJson).toHaveBeenLastCalledWith('/api/admin/activity', {
      hours: 24,
      kind: '',
      channel: '',
      only_problems: '',
      only_ai: '',
      user_id: sari.user_id,
      request_id: '',
      category: 'Hiburan',
    })
  })

  it('offers everyone, by their tag where no name may show', async () => {
    const people = [
      {
        who: 'ffeedd',
        user_id: 'ffeedd00-0000-0000-0000-000000000000',
        person: null,
        requests: 1,
        saved: 0,
        refused: 0,
        failed: 0,
      },
    ]
    vi.mocked(api.getJson).mockResolvedValue({ ...ACTIVITY, people })
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    await page.get('button[aria-label=Person]').trigger('click')
    expect(
      page
        .get('[role=listbox][aria-label=Person]')
        .findAll('[role=option]')
        .map((option) => option.text()),
    ).toEqual(['Everyone', 'ffeedd'])
  })
})

async function pick(page: VueWrapper, label: string, option: string): Promise<void> {
  await page.get(`button[aria-label=${label}]`).trigger('click')
  const options = page.get(`[role=listbox][aria-label=${label}]`).findAll('[role=option]')
  await options.find((candidate) => candidate.text() === option)?.trigger('click')
  await flushPromises()
}

describe('Proses Yosan on a phone', () => {
  async function page() {
    vi.mocked(api.getJson).mockResolvedValue(ACTIVITY)
    const shown = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    return shown
  }

  it('opens the first request in its card', async () => {
    const shown = await page()
    expect(shown.get('[data-test=request-row]').attributes('aria-expanded')).toBe('true')
  })

  it('closes the open card when it is tapped again', async () => {
    const shown = await page()
    await shown.get('[data-test=request-row]').trigger('click')
    expect(shown.get('[data-test=request-row]').attributes('aria-expanded')).toBe('false')
  })

  it('shows the request lookup once the header’s search is tapped', async () => {
    const shown = await page()
    const lookup = shown.get('[data-test=request-lookup]')
    expect(lookup.classes()).toContain('max-md:hidden')
    await shown.get('[data-test=lookup-open]').trigger('click')
    expect(lookup.classes()).not.toContain('max-md:hidden')
  })
})
