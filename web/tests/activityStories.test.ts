// Proses Yosan's stories: a draft and its save as one, each story's outcome in plain words,
// what changed before saving, picking a person, and looking a request up by id.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { ActivityRequest, ActivityStep, PersonCount } from '@/lib/activity'
import { buildStories, changesBetween, outcomeOf } from '@/lib/activityStories'
import PeopleSummary from '@/components/admin/PeopleSummary.vue'
import RequestLookup from '@/components/admin/RequestLookup.vue'

function request(fields: Partial<ActivityRequest>): ActivityRequest {
  return {
    request_id: 'r',
    kind: 'draft',
    status: 'succeeded',
    refusal_reason: null,
    cache_hit: null,
    started_at: '2026-12-08T09:00:00Z',
    latency_ms: 100,
    trace_id: null,
    who: '3f2a6c',
    for_business: false,
    ai_group: null,
    channel: 'telegram',
    steps: [],
    grades: [],
    ...fields,
  }
}

const SAVE = request({ request_id: 's1', kind: 'confirm' })
const DRAFT = request({ request_id: 'd1', details: { message: 'kopi 25rb', confirm_request_id: 's1' } })

describe('stories', () => {
  it('joins a draft and the save that kept it into one', () => {
    const stories = buildStories([SAVE, DRAFT])
    expect(stories).toHaveLength(1)
    expect(stories[0]?.request.request_id).toBe('d1')
    expect(stories[0]?.save?.request_id).toBe('s1')
  })

  it('keeps a save whose draft is not listed as a story of its own', () => {
    expect(buildStories([SAVE]).map((story) => story.request.request_id)).toEqual(['s1'])
  })

  it('says what each story came to', () => {
    expect(outcomeOf({ request: DRAFT, save: SAVE }).key).toBe('saved')
    expect(outcomeOf({ request: request({ kind: 'ask' }), save: null }).key).toBe('answered')
    expect(outcomeOf({ request: request({ details: { outcome: 'discarded' } }), save: null }).key).toBe('notSaved')
    expect(outcomeOf({ request: request({ details: { message: 'kopi' } }), save: null }).key).toBe('drafted')
    const refused = request({ status: 'refused', refusal_reason: 'rate_limited' })
    expect(outcomeOf({ request: refused, save: null })).toEqual({ key: 'refused', detail: 'rate_limited' })
  })

  it("ends a draft's story with its save: a save that failed makes the story failed", () => {
    const failedSave = request({ request_id: 's1', kind: 'confirm', status: 'failed' })
    expect(outcomeOf({ request: DRAFT, save: failedSave }).key).toBe('failed')
  })

  it('says only that a draft was read when its details are hidden, not that it waits for Save', () => {
    const hidden = request({ request_id: 'h1' })
    expect(outcomeOf({ request: hidden, save: null }).key).toBe('read')
  })

  it('names the step that failed and its error', () => {
    const step: ActivityStep = {
      step_id: 'x',
      step_kind: 'generate',
      attempt: 1,
      status: 'failed',
      error_type: 'timeout',
      latency_ms: 9000,
      input_tokens: 0,
      output_tokens: 0,
      model: null,
      estimated_cost_microusd: 0,
    }
    const failed = request({ kind: 'ask', status: 'failed', steps: [step] })
    expect(outcomeOf({ request: failed, save: null })).toEqual({ key: 'failed', detail: 'generate (timeout)' })
  })

  it('lists what changed between the reading and the entry', () => {
    const read = { transaction_name: 'kopi', amount_minor: 25000, category: 'Makan' }
    const entry = { transaction_name: 'kopi', amount_minor: 25000, category: 'Hiburan' }
    expect(changesBetween(read, entry)).toEqual(['category: Makan → Hiburan'])
  })
})

const PEOPLE: PersonCount[] = [
  {
    who: 'a1b2c3',
    user_id: 'a1b2c3d4-0000-0000-0000-000000000000',
    person: { user_id: 'a1b2c3d4-0000-0000-0000-000000000000', display_name: 'Sari', username: 'sari' },
    requests: 4,
    saved: 2,
    refused: 0,
    failed: 1,
  },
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

describe('the people', () => {
  it('shows everyone by id, and a name and @username only where it may', () => {
    const list = mount(PeopleSummary, { props: { people: PEOPLE, picked: '' } })
    const rows = list.findAll('[data-test=person-row]')
    expect(rows[0]?.text()).toContain('Sari')
    expect(rows[0]?.text()).toContain('@sari')
    expect(rows[0]?.text()).toContain('a1b2c3d4-0000-0000-0000-000000000000')
    expect(rows[0]?.text()).toContain('4 requests · 2 saved · 0 refused · 1 failed')
    expect(rows[1]?.text()).toContain('ffeedd00-0000-0000-0000-000000000000')
  })

  it('picks someone shown only by their tag too', async () => {
    const list = mount(PeopleSummary, { props: { people: PEOPLE, picked: '' } })
    await list.findAll('[data-test=person-row]')[1]!.trigger('click')
    expect(list.emitted('pick')?.[0]).toEqual(['ffeedd00-0000-0000-0000-000000000000'])
  })

  it("picks a person, and picking them again shows everyone's", async () => {
    const list = mount(PeopleSummary, { props: { people: PEOPLE, picked: '' } })
    await list.findAll('[data-test=person-row]')[0]!.trigger('click')
    expect(list.emitted('pick')?.[0]).toEqual(['a1b2c3d4-0000-0000-0000-000000000000'])
    await list.setProps({ picked: 'a1b2c3d4-0000-0000-0000-000000000000' })
    await list.findAll('[data-test=person-row]')[0]!.trigger('click')
    expect(list.emitted('pick')?.[1]).toEqual([''])
  })
})

describe('looking a request up', () => {
  it('takes a whole request id, and refuses anything else', async () => {
    const lookup = mount(RequestLookup, { props: { modelValue: '' } })
    await lookup.get('[data-test=request-id]').setValue('not-an-id')
    await lookup.get('form').trigger('submit')
    expect(lookup.text()).toContain("That isn't a request id")
    expect(lookup.emitted('update:modelValue')).toBeUndefined()
    const id = '3f2a6c1e-1111-2222-3333-444455556666'
    await lookup.get('[data-test=request-id]').setValue(id)
    await lookup.get('form').trigger('submit')
    expect(lookup.emitted('update:modelValue')?.[0]).toEqual([id])
  })
})
