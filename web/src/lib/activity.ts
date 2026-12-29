// What Ava did, for the admin's dashboard (D33): requests, their steps and their grades,
// as /api/admin/activity returns them. Metadata only: no question, answer or entry.
import type { AiGroup, AiShare } from './aiShare'
import { getJson, patchJson } from './api'
import { addDays } from './dateRange'
import type { Entry, EntryChanges } from './types'
import { LOCALES, type Lang } from './preferences'

// Where a request came from (src/ava/metadata/vocabulary.py: ChatChannel), in one list so
// the filter's options and the tag's words follow it when a channel is added.
export const CHANNELS = ['telegram', 'web', 'whatsapp'] as const
export type Channel = (typeof CHANNELS)[number]

export interface ActivityStep {
  step_id: string
  step_kind: string
  attempt: number
  status: 'succeeded' | 'failed'
  error_type: string | null
  latency_ms: number
  input_tokens: number
  output_tokens: number
  model: string | null
  estimated_cost_microusd: number
}

export interface ActivityGrade {
  grader: string
  graded_by: 'rule' | 'model'
  passed: boolean
  score: number | null
}

export interface ActivityRequest {
  request_id: string
  kind: string
  status: 'running' | 'succeeded' | 'failed' | 'refused'
  refusal_reason: string | null
  cache_hit: boolean | null
  started_at: string
  latency_ms: number | null
  trace_id: string | null
  who: string | null // a short tag from the person's id
  for_business: boolean
  channel: Channel | null // null: recorded before Yosan stored where a request came from
  steps: ActivityStep[]
  grades: ActivityGrade[]
  details?: ActivityDetails | null // only for requests that may show in full (agreement v3)
  person?: ActivityPerson | null // their name and id, only where it may show
  ai_group: AiGroup | null // whether the AI answered (D150); null for anything but a question
}

// A person on Proses Yosan who may show in full (agreement v3 on); their Telegram name and
// @username come only for the admin and people on v5 (D48), else null.
export interface ActivityPerson {
  user_id: string
  display_name: string | null
  username: string | null
  can_fix?: boolean // on the required agreement: the admin may fix their saved entries
}

// One person's counts for the window (src/ava/activity/people.py).
export interface PersonCount {
  who: string // the short tag from their id
  user_id: string // to pick them: their requests only
  person: ActivityPerson | null
  requests: number
  saved: number
  refused: number
  failed: number
}

// An entry or draft as the details show it: what Yosan read, or what it is now.
export interface EntryShape {
  status?: string
  transaction_name?: string
  amount_minor?: number | null
  amount_choices?: number[] | null
  currency?: string
  direction?: string
  category?: string | null
  occurred_on?: string
  occurred_time?: string | null
  why?: string
}

// A request in full (src/ava/activity/details.py): the message, what Yosan read or
// answered, and the draft or entry it became.
export interface ActivityDetails {
  message?: string | null
  read?: EntryShape
  answer?: string
  outcome?: string | null
  channel?: Channel // the thread the message was in
  confirm_request_id?: string | null // the save that kept this draft: the story's last step
  draft?: EntryShape
  entry?: Entry // the saved entry as it is now
}

export interface GraderRate {
  grader: string
  graded: number
  passed: number
  average_score: number | null
}

export interface ActivitySummary {
  requests: { kind: string; status: string; count: number }[]
  refusals: Record<string, number>
  cost_microusd: number
  spent_this_month_microusd: number
  answer_median_ms: number | null
  cache_hits: number
  asks: number
  grades: GraderRate[]
  feedback: Record<string, number>
}

export interface Activity {
  since: string
  monthly_budget_usd: number
  summary: ActivitySummary
  ai_share: AiShare // the window, person and channel picked (D150)
  requests: ActivityRequest[]
  people: PersonCount[]
  traces_url: string | null
}

// What Proses Yosan and the Logs page both filter by.
export interface RunFilter {
  kind: string // '' for every kind
  channel: Channel | '' // '' for every channel
  onlyProblems: boolean
  onlyAi: boolean // questions a model wrote or tried to write (D150)
  userId?: string // one person's requests
  requestId?: string // one request by its id, whatever its age
  category?: string // one category, among requests that may show in full
}

export interface ActivityFilter extends RunFilter {
  hours: number
}

// Where a page of the run history ended: the next page starts after this request (D101).
export interface RunCursor {
  started_at: string
  request_id: string
}

// A page of the run history (src/ava/api/activity_models.py: ActivityHistoryResponse).
export interface ActivityHistory {
  requests: ActivityRequest[]
  next_cursor: RunCursor | null // null: nothing older matches
  traces_url: string | null
}

// The Logs page's filter: the days are on this device's clock, as the page shows the times;
// '' leaves that end open (from the first request, or up to now).
export interface HistoryFilter extends RunFilter {
  fromDay: string
  toDay: string
  before?: RunCursor // the page before's next_cursor; none for the newest page
}

// The windows Proses Yosan looks back over, in hours: the last day, the last week.
export const DAY_HOURS = 24
export const WEEK_HOURS = 24 * 7

const MICROUSD_PER_USD = 1_000_000
const MS_PER_SECOND = 1000
const SECONDS_UNIT: Record<Lang, string> = { id: 'dtk', en: 's', ja: '秒' }

function runParams(filter: RunFilter): Record<string, string> {
  return {
    kind: filter.kind,
    channel: filter.channel,
    only_problems: filter.onlyProblems ? 'true' : '',
    only_ai: filter.onlyAi ? 'true' : '',
    user_id: filter.userId ?? '',
    request_id: filter.requestId ?? '',
    category: filter.category ?? '',
  }
}

export function loadActivity(filter: ActivityFilter): Promise<Activity> {
  return getJson<Activity>('/api/admin/activity', { hours: filter.hours, ...runParams(filter) })
}

// The moment a day starts on this device's clock, as Yosan reads moments ("…Z").
export function dayStartMoment(isoDay: string): string {
  const [year = 0, month = 1, day = 1] = isoDay.split('-').map(Number)
  return new Date(year, month - 1, day).toISOString()
}

export function loadHistory(filter: HistoryFilter): Promise<ActivityHistory> {
  return getJson<ActivityHistory>('/api/admin/activity/history', {
    ...runParams(filter),
    since: filter.fromDay ? dayStartMoment(filter.fromDay) : '',
    // Up to the end of the To day: before the next day starts.
    until: filter.toDay ? dayStartMoment(addDays(filter.toDay, 1)) : '',
    before_at: filter.before?.started_at ?? '',
    before_id: filter.before?.request_id ?? '',
  })
}

export function countWhere(summary: ActivitySummary, status?: string): number {
  return summary.requests
    .filter((row) => status === undefined || row.status === status)
    .reduce((sum, row) => sum + row.count, 0)
}

// "$0.0042": small sums keep their digits, since a whole day's spend is often under a cent.
export function dollars(microusd: number): string {
  const usd = microusd / MICROUSD_PER_USD
  return `$${usd < 0.01 ? usd.toFixed(4) : usd.toFixed(2)}`
}

export function duration(ms: number | null, lang: Lang): string {
  if (ms === null) return '—'
  if (ms < MS_PER_SECOND) return `${Math.round(ms)} ms`
  const seconds = new Intl.NumberFormat(LOCALES[lang], { maximumFractionDigits: 1 })
  return `${seconds.format(ms / MS_PER_SECOND)} ${SECONDS_UNIT[lang]}`
}

export function requestCost(request: ActivityRequest): number {
  return request.steps.reduce((sum, step) => sum + step.estimated_cost_microusd, 0)
}

export function hasProblem(request: ActivityRequest): boolean {
  return request.status === 'failed' || request.status === 'refused' || request.grades.some((g) => !g.passed)
}

export function traceLink(tracesUrl: string | null, traceId: string | null): string | null {
  if (!tracesUrl || !traceId) return null
  return `${tracesUrl.replace(/\/$/, '')}/trace/${traceId}`
}

// A saved entry the admin may fix from a story: the story's request says whose it is.
export interface FixTarget {
  requestId: string
  entry: Entry
  owner: string // their name or tag, for the panel's words
}

export function fixTarget(request: ActivityRequest): FixTarget | null {
  const entry = request.details?.entry
  if (!entry?.entry_id || !request.person?.can_fix) return null
  return { requestId: request.request_id, entry, owner: request.person.display_name ?? request.who ?? '' }
}

export async function fixEntry(target: FixTarget, changes: EntryChanges): Promise<Entry> {
  const path = `/api/admin/entries/${target.entry.entry_id}`
  const answer = await patchJson<{ entry: Entry }>(path, { ...changes, request_id: target.requestId })
  return answer.entry
}
