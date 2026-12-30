// The Paket page for a frozen account an approval opened (D160): open now, the paid days'
// dates, and no code or "start now", since starting sooner would only cost them days.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { session } from '@/lib/session'
import { planToday, requestIn, summaryWith, viewWith } from './planFixtures'
import { ME, pageWith } from './planPageMount'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ replace: vi.fn() }),
}))

beforeEach(() => {
  session.me = { ...ME }
})

afterEach(() => {
  vi.restoreAllMocks()
  session.me = null
})

describe('an approval that opened a frozen account (D160)', () => {
  const OPENED = viewWith(requestIn('approved', { code: '12345', starts_by: '2027-01-13', active_until: '2027-02-12' }))

  it('says it is open now and when the paid days run, and asks for no code', async () => {
    const today = { ...planToday('unpaid', '2027-01-02'), payment_waiting: 'start' as const }
    const page = await pageWith(summaryWith(today), OPENED)
    expect(page.get('[data-test=plan-opened-now]').text()).toBe(
      'Your account is open again now. Your paid days run from 13 Jan 2027 to 12 Feb 2027, by themselves.',
    )
    expect(page.find('[data-test=plan-activate]').exists()).toBe(false)
    expect(page.find('[data-test=plan-carries-on]').exists()).toBe(false)
  })
})
