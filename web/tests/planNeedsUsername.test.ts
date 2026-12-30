// The Paket page's username step (D144): a paid plan needs a Yosan username, so the step
// offers the box filled with a free suggestion; a save sends the page back to Ava for the
// sign-up, a refused one keeps the box with the field's words, and Ava away is a problem note.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import PlanRequestStep from '@/components/plan/PlanRequestStep.vue'
import * as api from '@/lib/api'
import { CHECK_PAUSE_MS, type CheckedName, type SavedName } from '@/lib/usernames'
import { planToday } from './planFixtures'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const STATE = { username: null, suggestion: 'citra2', changes_left: 3, next_change_on: null }
const FREE: CheckedName = { outcome: 'free', problem: null, suggestion: null }
const SET: SavedName = { outcome: 'set', username: 'citra2', problem: null, suggestion: null, next_change_on: null }
const TAKEN: SavedName = { ...SET, outcome: 'taken', username: null, suggestion: 'citra3' }
const TOO_MANY: SavedName = { ...SET, outcome: 'too_many', username: null }
const PROBLEMS = { proof: '', activate: '', cancel: '' }

async function usernameStep() {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => (path === '/api/username' ? STATE : FREE))
  const step = mount(PlanRequestStep, {
    props: {
      step: 'needs_username',
      request: null,
      payTo: null,
      today: planToday('free_month', '2027-02-03'),
      checkDays: { fewest: 1, most: 2 },
      busy: false,
      problems: PROBLEMS,
      canRetryProof: false,
      whatsAppChat: null,
      hasOnlyWhatsApp: false,
      siteKey: null,
      isPhone: false,
    },
  })
  await vi.advanceTimersByTimeAsync(CHECK_PAUSE_MS)
  await flushPromises()
  return step
}

async function saved(step: Awaited<ReturnType<typeof usernameStep>>): Promise<void> {
  await step.get('[data-test=plan-username]').trigger('submit')
  await flushPromises()
}

function boxOf(step: Awaited<ReturnType<typeof usernameStep>>): string {
  return (step.get('[data-test=username-input]').element as HTMLInputElement).value
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers({ shouldAdvanceTime: true })
})
afterEach(() => {
  vi.useRealTimers()
})

describe('the Paket username step', () => {
  it('shows the box filled with a free suggestion', async () => {
    const step = await usernameStep()
    expect(step.text()).toContain('Choose your Yosan username first')
    expect(boxOf(step)).toBe('citra2')
  })

  it('saves the name and has the page read Ava again for the sign-up', async () => {
    const step = await usernameStep()
    vi.mocked(api.postJson).mockResolvedValue(SET)
    await saved(step)
    expect(api.postJson).toHaveBeenCalledWith('/api/username', { username: 'citra2' })
    expect(step.emitted('username-saved')).toHaveLength(1)
  })

  it('keeps a taken name in the box with the field saying so', async () => {
    const step = await usernameStep()
    vi.mocked(api.postJson).mockResolvedValue(TAKEN)
    await saved(step)
    expect(step.emitted('username-saved')).toBeUndefined()
    expect(boxOf(step)).toBe('citra2')
    expect(step.get('[data-test=username-field]').text()).toContain('Taken.')
  })

  it('keeps the name when the web says too many tries', async () => {
    const step = await usernameStep()
    vi.mocked(api.postJson).mockResolvedValue(TOO_MANY)
    await saved(step)
    expect(step.emitted('username-saved')).toBeUndefined()
    expect(boxOf(step)).toBe('citra2')
    expect(step.get('[data-test=username-field]').text()).toContain('Too many tries.')
  })

  it('says Yosan is away when the save fails, and stays on the step', async () => {
    const step = await usernameStep()
    vi.mocked(api.postJson).mockRejectedValue(new TypeError('Failed to fetch'))
    await saved(step)
    expect(step.emitted('username-saved')).toBeUndefined()
    expect(step.get('[role=alert]').text()).toBe("Yosan can't be reached right now.")
    expect(boxOf(step)).toBe('citra2')
  })
})
