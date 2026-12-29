import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { ActivityHistory, ActivityRequest, RunCursor } from '@/lib/activity'
import { withDayHeadings } from '@/lib/dates'
import LogsPage from '@/pages/LogsPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

const HISTORY = '/api/admin/activity/history'
const PEOPLE = { people: [], required_version: 5, grace_days: 3, block_grace_days: 7 }

// A moment on this device's clock, as the page groups and bounds days by it.
function localMoment(day: number, hour: number): string {
  return new Date(2026, 11, day, hour).toISOString()
}

function run(id: string, startedAt: string): ActivityRequest {
  return {
    request_id: id,
    kind: 'draft',
    status: 'succeeded',
    refusal_reason: null,
    cache_hit: null,
    started_at: startedAt,
    latency_ms: 900,
    trace_id: null,
    who: '3f2a6c',
    for_business: false,
    ai_group: null,
    channel: 'web',
    steps: [],
    grades: [],
  }
}

function page(requests: ActivityRequest[], next: RunCursor | null): ActivityHistory {
  return { requests, next_cursor: next, traces_url: null }
}

const NEWEST = page([run('r3', localMoment(7, 10)), run('r2', localMoment(6, 18))], {
  started_at: localMoment(6, 18),
  request_id: 'r2',
})
const OLDER = page([run('r1', localMoment(6, 8))], null)

type Answer = ActivityHistory | (() => Promise<ActivityHistory>) // a function: answered when asked

// Each history call answers with the next page given; the people list answers as Admin's.
function answering(...pages: Answer[]): void {
  vi.mocked(api.getJson).mockImplementation((path: string) => {
    if (path !== HISTORY) return Promise.resolve(PEOPLE)
    const next = pages.shift() ?? page([], null)
    return typeof next === 'function' ? next() : Promise.resolve(next)
  })
}

function historyCalls(): Record<string, string>[] {
  return vi
    .mocked(api.getJson)
    .mock.calls.filter(([path]) => path === HISTORY)
    .map(([, query]) => query as Record<string, string>)
}

async function mounted() {
  const shown = mount(LogsPage, { global: { stubs: { RouterLink: true } } })
  await flushPromises()
  return shown
}

beforeEach(() => vi.clearAllMocks())

describe('the Logs page', () => {
  it('reads the newest page with both ends of the span open', async () => {
    answering(NEWEST)
    await mounted()
    expect(historyCalls()[0]).toMatchObject({ since: '', until: '', before_at: '', before_id: '' })
  })

  it('groups the runs under a heading for each day', async () => {
    answering(NEWEST)
    const shown = await mounted()
    expect(shown.findAll('[data-test=day-heading]')).toHaveLength(2)
    expect(shown.findAll('[data-test=request-row]')).toHaveLength(2)
  })

  it('loads the older page after the last run shown, and says when there is no more', async () => {
    answering(NEWEST, OLDER)
    const shown = await mounted()
    await shown.get('[data-test=load-older]').trigger('click')
    await flushPromises()
    expect(historyCalls()[1]).toMatchObject({ before_at: localMoment(6, 18), before_id: 'r2' })
    expect(shown.findAll('[data-test=request-row]')).toHaveLength(3)
    expect(shown.find('[data-test=load-older]').exists()).toBe(false)
    expect(shown.find('[data-test=logs-end]').exists()).toBe(true)
  })

  it('bounds the span by days on this device, up to the end of the To day', async () => {
    answering(NEWEST, NEWEST, NEWEST)
    const shown = await mounted()
    await shown.get('[data-test=date-from]').setValue('2026-12-01')
    await shown.get('[data-test=date-to]').setValue('2026-12-06')
    await flushPromises()
    expect(historyCalls().at(-1)).toMatchObject({
      since: new Date(2026, 11, 1).toISOString(),
      until: new Date(2026, 11, 7).toISOString(),
    })
  })

  it('opens an end of the span again when its day is cleared', async () => {
    answering(NEWEST, NEWEST, NEWEST)
    const shown = await mounted()
    await shown.get('[data-test=date-from]').setValue('2026-12-01')
    await shown.get('[data-test=date-from]').setValue('')
    await flushPromises()
    expect(historyCalls().at(-1)).toMatchObject({ since: '' })
  })

  it('drops an older page that arrives after the filter changed', async () => {
    let answerOlder: (value: ActivityHistory) => void = () => undefined
    const late = new Promise<ActivityHistory>((resolve) => (answerOlder = resolve))
    answering(NEWEST, () => late, page([run('p1', localMoment(5, 9))], null))
    const shown = await mounted()
    await shown.get('[data-test=load-older]').trigger('click')
    await shown.get('[role=switch]').trigger('click') // problems only: a new list
    await flushPromises()
    answerOlder(OLDER)
    await flushPromises()
    const ids = shown.findAll('[data-test=request-row]')
    expect(ids).toHaveLength(1)
  })

  it('reads on at once past a page with no rows but a cursor (a rare category)', async () => {
    answering(page([], { started_at: localMoment(7, 1), request_id: 'r9' }), OLDER)
    const shown = await mounted()
    expect(historyCalls()).toHaveLength(2)
    expect(historyCalls()[1]).toMatchObject({ before_at: localMoment(7, 1), before_id: 'r9' })
    expect(shown.findAll('[data-test=request-row]')).toHaveLength(1)
  })

  it('after ten empty pages offers older ones rather than saying nothing matched', async () => {
    const empty = page([], { started_at: localMoment(7, 1), request_id: 'r9' })
    answering(...Array.from({ length: 12 }, () => empty))
    const shown = await mounted()
    expect(historyCalls()).toHaveLength(10)
    expect(shown.find('[data-test=load-older]').exists()).toBe(true)
    expect(shown.text()).not.toContain('No requests match.')
  })

  it('keeps the list when an older page fails, and says why at its foot', async () => {
    answering(NEWEST, () => Promise.reject(new Error('offline')))
    const shown = await mounted()
    await shown.get('[data-test=load-older]').trigger('click')
    await flushPromises()
    expect(shown.findAll('[data-test=request-row]')).toHaveLength(2)
    expect(shown.get('[role=alert]').text()).not.toBe('')
  })
})

describe('the Logs page as its foot scrolls into view', () => {
  // A stand-in for the browser's watcher: each element watched is in view at once.
  class AlwaysInView {
    constructor(private readonly onSeen: (seen: { isIntersecting: boolean }[]) => void) {}
    observe(): void {
      queueMicrotask(() => this.onSeen([{ isIntersecting: true }]))
    }
    disconnect(): void {}
  }

  it('loads on while the foot stays in view after rows arrive', async () => {
    vi.stubGlobal('IntersectionObserver', AlwaysInView)
    const middle = page([run('r1', localMoment(6, 8))], { started_at: localMoment(6, 8), request_id: 'r1' })
    answering(NEWEST, middle, page([run('r0', localMoment(5, 8))], null))
    const shown = await mounted()
    await flushPromises()
    vi.unstubAllGlobals()
    expect(historyCalls()).toHaveLength(3)
    expect(shown.findAll('[data-test=request-row]')).toHaveLength(4)
  })
})

describe('a list grouped by day', () => {
  it('heads only the first item of each day', () => {
    const headed = withDayHeadings(
      ['a', 'b', 'c'],
      (item) => (item === 'c' ? '2026-12-05' : '2026-12-06'),
      (day) => day,
    )
    expect(headed.map((row) => row.heading)).toEqual(['2026-12-06', '', '2026-12-05'])
  })
})
