// How many questions needed the AI on Proses Yosan, and which (D150): the share's sums, the
// card with its two figures and its groups, the tag on each question, and the filter to the
// AI's questions on Proses Yosan and the Logs page. Every value here is made up.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { Activity, ActivityHistory, ActivityRequest } from '@/lib/activity'
import { AI_GROUPS, shareSums, type AiGroup, type AiShare } from '@/lib/aiShare'
import AiShareCard from '@/components/admin/AiShareCard.vue'
import AiTag from '@/components/admin/AiTag.vue'
import ActivityPage from '@/pages/ActivityPage.vue'
import LogsPage from '@/pages/LogsPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

const ACTIVITY_PATH = '/api/admin/activity'
const HISTORY_PATH = '/api/admin/activity/history'
const OUTSIDE_THE_SHARE: AiGroup[] = ['small_talk', 'unknown']
const PEOPLE = { people: [], required_version: 5, grace_days: 3, block_grace_days: 7 }

function shareOf(counts: Partial<Record<AiGroup, number>>, drafts = 0, draftsWithAi = 0): AiShare {
  const groups = AI_GROUPS.map((group) => ({
    group,
    count: counts[group] ?? 0,
    in_share: !OUTSIDE_THE_SHARE.includes(group),
  }))
  return { groups, drafts, drafts_with_ai: draftsWithAi, plan_questions: null }
}

function question(group: AiGroup | null): ActivityRequest {
  return {
    request_id: 'r1',
    kind: group ? 'ask' : 'draft',
    status: 'succeeded',
    refusal_reason: null,
    cache_hit: null,
    started_at: '2026-12-08T09:12:00Z',
    latency_ms: 120,
    trace_id: null,
    who: '3f2a6c',
    for_business: false,
    channel: 'telegram',
    ai_group: group,
    steps: [],
    grades: [],
  }
}

function activityWith(share: AiShare, requests: ActivityRequest[] = []): Activity {
  return {
    since: '2026-12-07T09:00:00Z',
    monthly_budget_usd: 3,
    traces_url: null,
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
    ai_share: share,
    people: [],
    requests,
  }
}

function lastQuery(path: string): Record<string, string> {
  const calls = vi.mocked(api.getJson).mock.calls.filter(([called]) => called === path)
  return calls.at(-1)?.[1] as Record<string, string>
}

async function turnOnOnlyAi(page: VueWrapper): Promise<void> {
  await page.get('[data-test=only-ai] [role=switch]').trigger('click')
  await flushPromises()
}

beforeEach(() => vi.clearAllMocks())

describe('the share of questions answered without the AI', () => {
  it('counts small talk and unknown questions out of the share', () => {
    const sums = shareSums(shareOf({ ai: 1, fixed: 2, cache: 1, small_talk: 5, unknown: 3 }))
    expect(sums).toEqual({ questions: 4, withAi: 1, withoutAiPercent: 75 })
  })

  it('never reads 100% without AI while one question used it', () => {
    expect(shareSums(shareOf({ ai: 1, plain: 299 })).withoutAiPercent).toBe(99)
  })

  it('reads a small group as under 1%, never 0%', () => {
    const card = mount(AiShareCard, { props: { share: shareOf({ ai: 1, plain: 299 }) } })
    expect(card.get('[data-test=ai-group-ai]').text()).toContain('<1%')
  })

  it('has no share when no question is counted', () => {
    expect(shareSums(shareOf({ small_talk: 2 })).withoutAiPercent).toBeNull()
  })
})

describe('the card', () => {
  it("shows the share, the AI's count and each group's part", () => {
    const card = mount(AiShareCard, { props: { share: shareOf({ ai: 1, plain: 2, fixed: 1, small_talk: 4 }) } })
    expect(card.get('[data-test=stat-ai-questions]').text()).toContain('75%')
    expect(card.get('[data-test=stat-ai-questions]').text()).toContain('1 of 4 used the AI')
    expect(card.get('[data-test=ai-group-plain]').text()).toContain('50%')
    expect(card.get('[data-test=ai-group-small_talk]').text()).toContain('not counted')
  })

  it('shows a dash, not 0% or 100%, for a window with no question', () => {
    const card = mount(AiShareCard, { props: { share: shareOf({}) } })
    const tile = card.get('[data-test=stat-ai-questions]').text()
    expect(tile).toContain('—')
    expect(tile).not.toMatch(/\d+%/)
  })

  it("shows a dash for each counted group's part in an empty window", () => {
    const card = mount(AiShareCard, { props: { share: shareOf({}) } })
    expect(card.get('[data-test=ai-group-ai]').text()).toContain('—')
    expect(card.get('[data-test=ai-group-small_talk]').text()).toContain('not counted')
  })

  it('says how many entries needed the AI for their category', () => {
    const card = mount(AiShareCard, { props: { share: shareOf({}, 4, 1) } })
    expect(card.get('[data-test=stat-ai-entries]').text()).toContain('1 of 4 needed the AI for their category')
  })

  it('shows unknown only when a question is in it', () => {
    const none = mount(AiShareCard, { props: { share: shareOf({ ai: 1 }) } })
    const some = mount(AiShareCard, { props: { share: shareOf({ ai: 1, unknown: 2 }) } })
    expect(none.find('[data-test=ai-group-unknown]').exists()).toBe(false)
    expect(some.find('[data-test=ai-group-unknown]').exists()).toBe(true)
  })

  it("says the judge isn't counted and its cost is in today's spend", () => {
    const card = mount(AiShareCard, { props: { share: shareOf({}) } })
    expect(card.text()).toContain('The AI judge isn’t counted: its cost is already in Spent today.')
  })
})

describe('the tag on each question', () => {
  it('reads AI for a question a model answered', () => {
    expect(mount(AiTag, { props: { group: 'ai' } }).text()).toBe('AI')
  })

  it('names how a question was answered without the AI', () => {
    expect(mount(AiTag, { props: { group: 'fixed' } }).text()).toBe('No AI · Fixed answer')
  })

  it('reads unknown, on a dashed edge, for a question with no route', () => {
    const tag = mount(AiTag, { props: { group: 'unknown' } })
    expect(tag.text()).toBe('Unknown')
    expect(tag.classes()).toContain('border-dashed')
  })

  it('shows nothing for anything but a question', () => {
    expect(mount(AiTag, { props: { group: null } }).html()).not.toContain('ai-tag')
  })
})

describe('Proses Yosan', () => {
  it("shows the card and each question's tag, and asks for the AI's only once switched on", async () => {
    vi.mocked(api.getJson).mockResolvedValue(activityWith(shareOf({ ai: 1 }), [question('cache')]))
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(page.find('[data-test=ai-share]').exists()).toBe(true)
    expect(page.get('[data-test=request-row] [data-test=ai-tag-cache]').text()).toBe('No AI · From the cache')
    expect(lastQuery(ACTIVITY_PATH).only_ai).toBe('')
    await turnOnOnlyAi(page)
    expect(lastQuery(ACTIVITY_PATH).only_ai).toBe('true')
  })
})

describe('the Logs page', () => {
  it("tags each question and asks the history for the AI's only once switched on", async () => {
    const history: ActivityHistory = { requests: [question('ai')], next_cursor: null, traces_url: null }
    vi.mocked(api.getJson).mockImplementation((path: string) =>
      Promise.resolve(path === HISTORY_PATH ? history : PEOPLE),
    )
    const page = mount(LogsPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(page.get('[data-test=request-row] [data-test=ai-tag-ai]').text()).toBe('AI')
    expect(lastQuery(HISTORY_PATH).only_ai).toBe('')
    await turnOnOnlyAi(page)
    expect(lastQuery(HISTORY_PATH).only_ai).toBe('true')
  })
})
