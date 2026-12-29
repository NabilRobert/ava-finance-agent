// Fixing someone's entry from Proses Yosan (agreement v4), and the reusable pieces it is
// built from: the currency's symbol, the shared form helpers, the fields' props, and the
// form panel that saves through whatever it is given.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { Activity, ActivityRequest } from '@/lib/activity'
import { changesFrom, editedFrom } from '@/lib/entryForm'
import { amountForInput, currencySymbol } from '@/lib/money'
import type { Entry } from '@/lib/types'
import RequestRow from '@/components/admin/RequestRow.vue'
import EntryFields from '@/components/entries/EntryFields.vue'
import ActivityPage from '@/pages/ActivityPage.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  patchJson: vi.fn(),
}))

const ENTRY: Entry = {
  entry_id: 'e1',
  transaction_name: 'kopi',
  amount_minor: 25000,
  currency: 'IDR',
  occurred_on: '2026-12-08',
  occurred_time: '08:15',
  direction: 'spending',
  category: 'Makan',
}
const SARI = { user_id: 'u1', display_name: 'Sari', username: 'sari', can_fix: true }
const STORY: ActivityRequest = {
  request_id: 'r1',
  kind: 'draft',
  status: 'succeeded',
  refusal_reason: null,
  cache_hit: null,
  started_at: '2026-12-08T09:12:00Z',
  latency_ms: 120,
  trace_id: null,
  who: 'a9617e',
  for_business: false,
  ai_group: null,
  channel: 'telegram',
  steps: [],
  grades: [],
  person: SARI,
  details: { message: 'kopi 25rb', entry: ENTRY, outcome: 'saved' },
}
const ACTIVITY: Activity = {
  since: '2026-12-08T00:00:00Z',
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
  } as unknown as Activity['summary'],
  ai_share: { groups: [], drafts: 0, drafts_with_ai: 0, plan_questions: null },
  people: [],
  requests: [STORY],
}

beforeEach(() => vi.clearAllMocks())

describe('the reusable entry pieces', () => {
  it('names each currency by its own symbol', () => {
    expect(currencySymbol('IDR')).toBe('Rp')
    expect(currencySymbol('JPY')).toBe('¥')
    expect(amountForInput(1200, 'JPY')).toBe('1,200')
    expect(amountForInput(87500, 'IDR')).toBe('87.500')
  })

  it('leaves the kind out of the changes when the form may not change it', () => {
    const form = editedFrom(ENTRY)
    expect(changesFrom(form, 25000, false)).not.toHaveProperty('direction')
    expect(changesFrom(form, 25000)).toHaveProperty('direction', 'spending')
  })

  it("shows a yen entry's amount with ¥ and can hide the kind", () => {
    const fields = mount(EntryFields, {
      props: { modelValue: editedFrom({ ...ENTRY, currency: 'JPY' }), currency: 'JPY', canChangeKind: false },
    })
    expect(fields.text()).toContain('¥')
    expect(fields.text()).not.toContain('Rp')
    expect(fields.find('[role=radiogroup]').exists()).toBe(false)
  })
})

describe('fixing an entry from a story', () => {
  it('offers the fix only for someone on the newest agreement', async () => {
    const onV3 = { ...STORY, person: { ...SARI, can_fix: false } }
    const row = mount(RequestRow, { props: { request: onV3, tracesUrl: null, isOpen: true } })
    expect(row.find('[data-test=fix-entry]').exists()).toBe(false)
  })

  it('saves the fix with its story and opens the list again', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ACTIVITY)
    vi.mocked(api.patchJson).mockResolvedValue({ entry: { ...ENTRY, category: 'Hiburan' } })
    const page = mount(ActivityPage, { global: { stubs: { RouterLink: true } }, attachTo: document.body })
    await flushPromises()
    await page.get('[data-test=request-row]').trigger('click')
    await page.get('[data-test=fix-entry]').trigger('click')
    expect(document.body.textContent).toContain('Sari will be told on Telegram')
    // The panel opens over the page, at the end of the body (OverlayPanel's Teleport).
    const panel = document.body.querySelector<HTMLFormElement>('[data-test=entry-form-panel]')
    const category = panel?.querySelector<HTMLSelectElement>('[data-test=edit-category]')
    if (!panel || !category) throw new Error('the fix panel did not open')
    category.value = 'Hiburan'
    category.dispatchEvent(new Event('change'))
    panel.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(api.patchJson).toHaveBeenCalledWith('/api/admin/entries/e1', {
      transaction_name: 'kopi',
      amount_minor: 25000,
      occurred_on: '2026-12-08',
      occurred_time: '08:15',
      category: 'Hiburan',
      request_id: 'r1',
    })
    expect(document.body.querySelector('[data-test=entry-form-panel]')).toBeNull()
    expect(api.getJson).toHaveBeenCalledTimes(2)
    page.unmount()
  })
})
