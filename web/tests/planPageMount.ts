// Mounting the Paket page for its tests (D135), with Ava's answers made up: the plan summary,
// the request view, the person's own payments (none unless given) and their WhatsApp,
// connected unless `isWhatsAppConnected` says otherwise. A test file still mocks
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
const CHAT = 'https://wa.me/620000000000'
export const mountOptions = { isWhatsAppConnected: true }

export function answering(summary: PlanSummary | Error, view: PlanRequestView, payments: OwnPayments | Error): void {
  vi.spyOn(api, 'getJson').mockImplementation(async (path: string) => {
    if (path === '/api/whatsapp') {
      const connectedAt = mountOptions.isWhatsAppConnected ? '2027-01-02T03:00:00Z' : null
      return { is_on: true, chat_link: CHAT, connected_at: connectedAt }
    }
    if (path === '/api/username') return { username: null, suggestion: 'citra2', changes_left: 3, next_change_on: null }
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
