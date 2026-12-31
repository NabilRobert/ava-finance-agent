// A time from the server is shown as its day on the reader's clock, not UTC's: in Jakarta UTC's
// day is yesterday until 07:00 (bug 298). A plain day stays that day in every time zone; it is
// tested west of UTC, where reading it as a moment would show the day before.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ApprovedPeople from '@/components/admin/ApprovedPeople.vue'
import InviteLink from '@/components/businesses/InviteLink.vue'
import PaymentCard from '@/components/payments/PaymentCard.vue'
import ReceiptViewer from '@/components/receipts/ReceiptViewer.vue'
import * as api from '@/lib/api'
import type { PaymentItem } from '@/lib/payments'
import type { ApprovedPerson, Entry } from '@/lib/types'
import { personWith } from './adminFixtures'
import { requestIn } from './planFixtures'

const JAKARTA = 'Asia/Jakarta'
const LOS_ANGELES = 'America/Los_Angeles'
const EARLY_IN_JAKARTA = '2026-12-30T23:47:00Z' // 06:47 on the 31st there

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllEnvs()
  vi.restoreAllMocks()
})

const readFrom = (zone: string): void => void vi.stubEnv('TZ', zone)

function paymentText(changes: Partial<PaymentItem['request']>, standing: PaymentItem['standing'] = null): string {
  const item: PaymentItem = {
    request: requestIn('active', changes),
    tag: 'Y-7Q2',
    display_name: 'Contoh Orang',
    yosan_username: null,
    telegram_username: null,
    contact_number: null,
    channel: 'telegram',
    plan_now: null,
    proofs: [],
    ends_on_if_approved: null,
    standing,
  }
  return mount(PaymentCard, { props: { item, busy: false } }).text()
}

function personText(changes: Partial<ApprovedPerson>): string {
  const props = { people: [personWith(changes)], requiredVersion: 8, graceDays: 3, blockGraceDays: 7 }
  return mount(ApprovedPeople, { props }).text()
}

describe('a time is shown as its day on the reader’s clock', () => {
  it('on a payment: when they signed up and when it was sent back', () => {
    readFrom(JAKARTA)
    expect(paymentText({ created_at: EARLY_IN_JAKARTA })).toContain('31 Dec 2026')
    expect(paymentText({ returned_at: EARLY_IN_JAKARTA })).toContain('31 Dec 2026')
  })

  it.each(['joined_at', 'delete_after', 'frozen_at'] as const)('on the admin’s list: %s', (field) => {
    readFrom(JAKARTA)
    expect(personText({ [field]: EARLY_IN_JAKARTA })).toContain('31 Dec 2026')
  })

  it('under a receipt', () => {
    readFrom(JAKARTA)
    const receipt = {
      attachment_id: 'a1',
      entry_id: 'e1',
      media_type: 'image/webp',
      size_bytes: 1000,
      created_at: EARLY_IN_JAKARTA,
    }
    const entry: Entry = {
      entry_id: 'e1',
      transaction_name: 'Gojek',
      amount_minor: 25000,
      currency: 'IDR',
      occurred_on: '2026-12-03',
      direction: 'spending',
      category: null,
      receipts: [receipt],
    }
    const viewer = mount(ReceiptViewer, {
      props: { entry, businessId: null },
      global: { stubs: { teleport: true } },
    })
    expect(viewer.text()).toContain('31 Dec')
  })

  it('on an invite link: the last of its 7 days', async () => {
    readFrom(JAKARTA)
    vi.useFakeTimers({ now: new Date(EARLY_IN_JAKARTA), toFake: ['Date'] })
    vi.spyOn(api, 'postJson').mockResolvedValue({ link: 'https://t.me/yosan_bot?start=join_x' })
    const shown = mount(InviteLink, { props: { businessId: 'b1' } })
    await shown.get('[data-test=invite-make]').trigger('click')
    await flushPromises()
    expect(shown.text()).toContain('7 Jan')
  })
})

describe('a plain day stays the same day in every time zone', () => {
  it('on a payment: the first and last paid day, and the day it starts by itself', () => {
    readFrom(LOS_ANGELES)
    expect(paymentText({ first_day: '2027-01-15' }, 'upcoming')).toContain('15 Jan 2027')
    expect(paymentText({ active_until: '2027-02-14' })).toContain('14 Feb 2027')
    expect(paymentText({ starts_by: '2027-01-12' })).toContain('12 Jan 2027')
  })

  it('on the admin’s list: since when an account is frozen for not paying, and its deletion', () => {
    readFrom(LOS_ANGELES)
    const text = personText({ unpaid_frozen_on: '2026-12-05', unpaid_deleted_on: '2027-01-04' })
    expect(text).toContain('5 Dec 2026')
    expect(text).toContain('4 Jan 2027')
  })
})
