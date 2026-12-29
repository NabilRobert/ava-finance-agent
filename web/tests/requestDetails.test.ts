// A request in full on Proses Yosan: its message in the closed row, and opened, what Yosan
// read, the entry it was saved as and what became of it.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { ActivityRequest } from '@/lib/activity'
import RequestRow from '@/components/admin/RequestRow.vue'

const REQUEST: ActivityRequest = {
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
  channel: 'telegram',
  steps: [],
  grades: [],
  details: {
    message: 'nonton doomsday 90rb tgl 16 dec jam 19.30',
    read: {
      status: 'draft',
      transaction_name: 'doomsday',
      amount_minor: 90000,
      currency: 'IDR',
      occurred_on: '2026-12-16',
      occurred_time: '19:30',
      category: 'Hiburan',
    },
    entry: {
      entry_id: 'e1',
      transaction_name: 'doomsday',
      amount_minor: 95000,
      currency: 'IDR',
      occurred_on: '2026-12-16',
      direction: 'spending',
      category: 'Hiburan',
    },
    outcome: 'saved',
  },
}

describe('a request in full', () => {
  it('shows its message in the closed row', () => {
    const row = mount(RequestRow, { props: { request: REQUEST, tracesUrl: null, isOpen: false } })
    expect(row.get('[data-test=request-message]').text()).toContain('nonton doomsday 90rb')
    expect(row.find('[data-test=request-details]').exists()).toBe(false)
  })

  it('opened, shows what Yosan read, what it was saved as and the outcome', async () => {
    const row = mount(RequestRow, { props: { request: REQUEST, tracesUrl: null, isOpen: true } })
    const details = row.get('[data-test=request-details]').text()
    expect(details).toContain('doomsday · Rp90.000 · 2026-12-16 19:30 · Hiburan')
    expect(details).toContain('Saved as')
    expect(details).toContain('Rp95.000')
    expect(details).toContain('Saved')
  })

  it('writes each amount in its kind’s colour', () => {
    const row = mount(RequestRow, { props: { request: REQUEST, tracesUrl: null, isOpen: true } })
    expect(row.get('[data-test=request-details] .text-neg').text()).toBe('Rp90.000')
  })

  it('asks the page to open it when tapped', async () => {
    const row = mount(RequestRow, { props: { request: REQUEST, tracesUrl: null, isOpen: false } })
    await row.get('[data-test=request-row]').trigger('click')
    expect(row.emitted('toggle')).toHaveLength(1)
  })

  it('shows nothing extra for a request without details', () => {
    const row = mount(RequestRow, { props: { request: { ...REQUEST, details: null }, tracesUrl: null, isOpen: false } })
    expect(row.find('[data-test=request-message]').exists()).toBe(false)
  })
})
