// Where each request came from on Proses Yosan and the Logs page: the tag on a row and in
// the opened story, and the channel filter, which asks for one channel only once it's chosen.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { CHANNELS, type Activity, type ActivityHistory, type ActivityRequest, type Channel } from '@/lib/activity'
import ChannelTag from '@/components/admin/ChannelTag.vue'
import ActivityPage from '@/pages/ActivityPage.vue'
import LogsPage from '@/pages/LogsPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

const ACTIVITY_PATH = '/api/admin/activity'
const HISTORY_PATH = '/api/admin/activity/history'
const ENGLISH_LABELS: Record<Channel, string> = { telegram: 'Telegram', web: 'Web', whatsapp: 'WhatsApp' }

function request(channel: Channel | null): ActivityRequest {
  return {
    request_id: 'r1',
    kind: 'draft',
    status: 'succeeded',
    refusal_reason: null,
    cache_hit: null,
    started_at: '2026-12-08T09:12:00Z',
    latency_ms: 120,
    trace_id: null,
    who: '3f2a6c',
    for_business: false,
    ai_group: null,
    channel,
    steps: [],
    grades: [],
  }
}

function activityWith(requests: ActivityRequest[]): Activity {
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
    ai_share: { groups: [], drafts: 0, drafts_with_ai: 0, plan_questions: null },
    people: [],
    requests,
  }
}

const EMPTY_HISTORY: ActivityHistory = { requests: [], next_cursor: null, traces_url: null }
const PEOPLE = { people: [], required_version: 5, grace_days: 3, block_grace_days: 7 }

function lastQuery(path: string): Record<string, string> {
  const calls = vi.mocked(api.getJson).mock.calls.filter(([called]) => called === path)
  return calls.at(-1)?.[1] as Record<string, string>
}

async function pickChannel(page: VueWrapper, label: string): Promise<void> {
  await page.get('button[aria-label="Every channel"]').trigger('click')
  const options = page.get('[role=listbox][aria-label="Every channel"]').findAll('[role=option]')
  await options.find((option) => option.text() === label)?.trigger('click')
  await flushPromises()
}

async function mountActivity(requests: ActivityRequest[]): Promise<VueWrapper> {
  vi.mocked(api.getJson).mockResolvedValue(activityWith(requests))
  const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } } })
  await flushPromises()
  return page
}

beforeEach(() => vi.clearAllMocks())

describe('the channel tag', () => {
  it.each(CHANNELS)("shows the %s channel's name", (channel) => {
    const tag = mount(ChannelTag, { props: { channel } })
    expect(tag.text()).toBe(ENGLISH_LABELS[channel])
    expect(tag.attributes('data-test')).toBe(`channel-tag-${channel}`)
  })

  it('reads unknown for a request recorded before the channel was stored', () => {
    const tag = mount(ChannelTag, { props: { channel: null } })
    expect(tag.text()).toBe('Unknown')
    expect(tag.classes()).toContain('border-dashed')
  })
})

describe('the channel on Proses Yosan', () => {
  it("shows a row's channel in the row and in the opened story's header", async () => {
    const page = await mountActivity([request('whatsapp')])
    expect(page.get('[data-test=request-row] [data-test=channel-tag-whatsapp]').text()).toBe('WhatsApp')
    expect(page.get('[data-test=request-panel] [data-test=channel-tag-whatsapp]').text()).toBe('WhatsApp')
  })

  it('leaves the channel out of where a request was made, as the tag says it', async () => {
    const page = await mountActivity([request('telegram')])
    const header = page.get('[data-test=request-panel] header').text()
    expect(header.split('Telegram')).toHaveLength(2) // once: the tag's own word
  })

  it('offers every channel from the shared list after "every channel"', async () => {
    const page = await mountActivity([])
    await page.get('button[aria-label="Every channel"]').trigger('click')
    const offered = page
      .get('[role=listbox][aria-label="Every channel"]')
      .findAll('[role=option]')
      .map((option) => option.text())
    expect(offered).toEqual(['Every channel', ...CHANNELS.map((channel) => ENGLISH_LABELS[channel])])
  })

  it('asks for one channel only once it is chosen', async () => {
    const page = await mountActivity([])
    expect(lastQuery(ACTIVITY_PATH).channel).toBe('')
    await pickChannel(page, 'WhatsApp')
    expect(lastQuery(ACTIVITY_PATH).channel).toBe('whatsapp')
  })
})

describe('the channel on the Logs page', () => {
  async function mountLogs(history: ActivityHistory): Promise<VueWrapper> {
    vi.mocked(api.getJson).mockImplementation((path: string) =>
      Promise.resolve(path === HISTORY_PATH ? history : PEOPLE),
    )
    const page = mount(LogsPage, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    return page
  }

  it("shows each run's channel in its row, unknown where it wasn't stored", async () => {
    const page = await mountLogs({ ...EMPTY_HISTORY, requests: [request(null)] })
    expect(page.get('[data-test=request-row] [data-test=channel-tag-unknown]').text()).toBe('Unknown')
  })

  it('asks the history for one channel only once it is chosen', async () => {
    const page = await mountLogs(EMPTY_HISTORY)
    expect(lastQuery(HISTORY_PATH).channel).toBe('')
    await pickChannel(page, 'Telegram')
    expect(lastQuery(HISTORY_PATH).channel).toBe('telegram')
  })
})
