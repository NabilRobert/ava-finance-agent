// The free-month list on the admin page (D161): its card shows only while plans are on, says how
// many identifiers used their free month, and lets the admin give someone theirs again by typing
// an id, a number or an email. The answer says what the person really has: until which day, that
// it is over, that they must sign up first, or that their paid days stay.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { ownPlan } from '@/lib/ownPlan'
import AdminView from '@/pages/AdminPage.vue'
import { planToday, summaryWith } from './planFixtures'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const LIST = '/api/admin/free-month-list'
const CARD = '[data-test=free-month-list]'
const PLANS_ON = summaryWith(planToday('paid', '2027-06-30'))

beforeEach(() => {
  vi.clearAllMocks()
  Object.assign(ownPlan, { today: null, reminder: null })
})

async function opened(): Promise<VueWrapper> {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/admin/activity') throw new Error('no activity here')
    if (path === '/api/admin/people') return { people: [], required_version: 5, grace_days: 3, block_grace_days: 7 }
    if (path === LIST) return { count: 3 }
    if (path === '/api/admin/blocked-list') return { count: 0 }
    return { businesses: [] }
  })
  const page = mount(AdminView)
  await flushPromises()
  return page
}

// Ava's answer: an account's cut month given back, unless a test says otherwise.
function given(changes: object = {}): object {
  return { removed: 2, account: 'changed', free_month_ends_on: '2027-04-09', is_free_month_over: false, ...changes }
}

async function removeOne(answer: object): Promise<string> {
  ownPlan.today = PLANS_ON
  const page = await opened()
  vi.mocked(api.postJson).mockResolvedValue(answer)
  await page.get('[data-test=free-month-typed]').setValue(' +62 812 0000 282 ')
  await page.get(`${CARD} form`).trigger('submit')
  await flushPromises()
  return page.get(`${CARD} [role=status]`).text()
}

describe('the free-month list', () => {
  it('is hidden, and not asked for, while plans are off', async () => {
    const page = await opened()
    expect(page.find(CARD).exists()).toBe(false)
    expect(api.getJson).not.toHaveBeenCalledWith(LIST)
  })

  it('shows its count once the shell has read that plans are on', async () => {
    const page = await opened()
    ownPlan.today = PLANS_ON
    await flushPromises()
    expect(page.get('[data-test=free-month-count]').text()).toBe('3 identifiers have used their free month.')
  })

  it('sends what was typed and names the day the month now runs until', async () => {
    expect(await removeOne(given())).toBe('Removed: their free month now runs until 9 Apr 2027.')
    expect(api.postJson).toHaveBeenCalledWith(`${LIST}/removals`, { identifier: '+62 812 0000 282' })
  })

  it('says so when the month given back is over already', async () => {
    expect(await removeOne(given({ is_free_month_over: true }))).toContain('was over on 9 Apr 2027')
  })

  it('names the real last day of an account whose month was never cut', async () => {
    expect(await removeOne(given({ account: 'unchanged' }))).toContain('until 9 Apr 2027')
  })

  it('counts an account whose month came back with nothing left on the list', async () => {
    expect(await removeOne(given({ removed: 0 }))).toContain('until 9 Apr 2027')
  })

  it('says what a person with no account gets when they sign up', async () => {
    expect(await removeOne(given({ account: 'none', free_month_ends_on: null }))).toContain('if that person signs up')
  })

  it('says only that they were removed when no day is known', async () => {
    expect(await removeOne(given({ free_month_ends_on: null }))).toBe('Removed from the list.')
  })

  it('says the days of someone who paid stay as they are', async () => {
    expect(await removeOne(given({ account: 'paid' }))).toContain('already paid')
  })

  it.each(['none', 'unchanged', 'paid'])('says when nothing matches (account: %s)', async (account) => {
    expect(await removeOne(given({ removed: 0, account }))).toContain('No entry matches')
  })

  it('says why when the removal fails, and lets the admin try again', async () => {
    ownPlan.today = PLANS_ON
    const page = await opened()
    vi.mocked(api.postJson).mockRejectedValue(new Error('offline'))
    await page.get('[data-test=free-month-typed]').setValue('123')
    await page.get(`${CARD} form`).trigger('submit')
    await flushPromises()
    expect(page.find(`${CARD} [role=alert]`).exists()).toBe(true)
    expect(page.get('[data-test=free-month-remove]').attributes('disabled')).toBeUndefined()
  })
})
