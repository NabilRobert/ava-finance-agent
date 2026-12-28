// Mounting the Paket page for its tests (D135), with Ava's answers made up: the plan summary,
// the request view and the person's own payments (none unless given). A test file still mocks
// vue-router itself, as vi.mock only works at the top of a test file.
import { RouterLinkStub, flushPromises, mount } from '@vue/test-utils'
import { vi } from 'vitest'
import * as api from '@/lib/api'
import type { OwnPayments } from '@/lib/ownPayments'
import type { PlanRequestView, PlanSummary } from '@/lib/plan'
import PlanPage from '@/pages/PlanPage.vue'

const STUBS = { stubs: { teleport: true, RouterLink: RouterLinkStub } }
export const ME = { signed_in: true, status: 'approved' as const, bot_username: 'yosan_demo_bot', bot_id: '1000' }

export const NO_PAYMENTS: OwnPayments = { items: [], next: null }

export function answering(summary: PlanSummary | Error, view: PlanRequestView, payments: OwnPayments | Error): void {
  vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
    if (path === '/api/whatsapp/chat') return { is_on: true, chat_link: 'https://wa.me/620000000000' }
    if (path === '/api/plan/payments') {
      if (payments instanceof Error) throw payments
      return structuredClone(payments)
    }
    if (summary instanceof Error) throw summary
    return structuredClone(path === '/api/plan' ? summary : view)
  })
}

export async function pageWith(
  summary: PlanSummary | Error,
  view: PlanRequestView,
  payments: OwnPayments | Error = NO_PAYMENTS,
) {
  answering(summary, view, payments)
  const page = mount(PlanPage, { global: STUBS })
  await flushPromises()
  return page
}
