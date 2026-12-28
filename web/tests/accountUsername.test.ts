// The Yosan username on Account (D144): the current name and Change, which opens the username
// screen's box and check; how many changes are left, or the day one comes back; a refused save
// keeps the box open with the reason, and Cancel keeps the old name.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import type { CheckedName, SavedName, UsernameState } from '@/lib/usernames'
import UsernameRow from '@/components/account/UsernameRow.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const STATE: UsernameState = { username: 'citra', suggestion: 'citra2', changes_left: 2, next_change_on: null }
const OWN: CheckedName = { outcome: 'own', problem: null, suggestion: null }
const NOTHING_SAVED = { username: 'citra', problem: null, suggestion: null, next_change_on: null }

let state: UsernameState = STATE

function answering(): void {
  vi.mocked(api.getJson).mockImplementation(async (path: string) => {
    if (path === '/api/username') return state
    return OWN
  })
}

function saving(answer: () => Promise<SavedName>): void {
  vi.mocked(api.postJson).mockImplementation(async () => answer())
}

async function row() {
  answering()
  const view = mount(UsernameRow)
  await flushPromises()
  return view
}

async function changeTo(view: Awaited<ReturnType<typeof row>>, name: string): Promise<void> {
  await view.get('[data-test=username-change]').trigger('click')
  await view.get('[data-test=username-input]').setValue(name)
  await view.get('[data-test=username-change-form]').trigger('submit')
  await flushPromises()
}

function typedName(view: Awaited<ReturnType<typeof row>>): string {
  return (view.get('[data-test=username-input]').element as HTMLInputElement).value
}

beforeEach(() => {
  vi.clearAllMocks()
  state = STATE
})

describe('the username on Account', () => {
  it('shows the current name', async () => {
    const view = await row()
    expect(view.get('[data-test=username-current]').text()).toBe('citra')
  })

  it('shows how many changes are left in the 30 days', async () => {
    const view = await row()
    expect(view.get('[data-test=username-row]').text()).toContain('2 more changes in 30 days')
  })

  it('Change opens the box filled with the current name', async () => {
    const view = await row()
    expect(view.find('[data-test=username-input]').exists()).toBe(false)
    await view.get('[data-test=username-change]').trigger('click')
    expect(typedName(view)).toBe('citra')
  })

  it('a save sets the name and closes the box with the new name', async () => {
    saving(async () => ({ ...NOTHING_SAVED, outcome: 'set', username: 'citra.k' }))
    const view = await row()
    state = { ...STATE, username: 'citra.k', changes_left: 1 }
    await changeTo(view, 'citra.k')
    expect(api.postJson).toHaveBeenCalledWith('/api/username', { username: 'citra.k' })
    expect(view.find('[data-test=username-change-form]').exists()).toBe(false)
    expect(view.get('[data-test=username-current]').text()).toBe('citra.k')
    expect(view.get('[data-test=username-row]').text()).toContain('1 more change in 30 days')
    expect(view.emitted('saved')).toEqual([['citra.k']])
  })

  it('a taken name shows in the field and keeps the box open', async () => {
    saving(async () => ({ ...NOTHING_SAVED, outcome: 'taken', suggestion: 'dewi3' }))
    const view = await row()
    await changeTo(view, 'dewi')
    expect(view.get('[data-test=username-field]').text()).toContain('Taken.')
    expect(view.get('[data-test=username-use-suggestion]').text()).toContain('dewi3')
    expect(typedName(view)).toBe('dewi')
  })

  it('a name breaking a rule says which rule and keeps the box open', async () => {
    saving(async () => ({ ...NOTHING_SAVED, outcome: 'invalid', problem: 'not_a_letter_first' }))
    const view = await row()
    await changeTo(view, '1citra')
    expect(view.get('[data-test=username-field]').text()).toContain('Start with a letter.')
    expect(view.find('[data-test=username-change-form]').exists()).toBe(true)
  })

  it('too many tries shows the field message and keeps the typed name', async () => {
    vi.mocked(api.postJson).mockRejectedValue(new api.ApiError(429, 'rate_limited'))
    const view = await row()
    await changeTo(view, 'citra.k')
    expect(view.get('[data-test=username-field]').text()).toContain('Too many tries.')
    expect(typedName(view)).toBe('citra.k')
    expect(view.find('[data-test=username-row-problem]').exists()).toBe(false)
  })

  it('with no changes left, says from which day one comes back and offers no change', async () => {
    state = { ...STATE, changes_left: 0, next_change_on: '2027-01-20' }
    const view = await row()
    expect(view.get('[data-test=username-row]').text()).toContain('You can change it again from 20 January 2027.')
    expect(view.get('[data-test=username-change]').attributes('disabled')).toBeDefined()
  })

  it('a save refused by the change limit closes the box and says the day', async () => {
    saving(async () => ({ ...NOTHING_SAVED, outcome: 'change_limit', next_change_on: '2027-01-20' }))
    const view = await row()
    await changeTo(view, 'citra.k')
    expect(view.find('[data-test=username-change-form]').exists()).toBe(false)
    expect(view.get('[data-test=username-current]').text()).toBe('citra')
    expect(view.get('[data-test=username-row]').text()).toContain('from 20 January 2027.')
  })

  it('Cancel closes the box and keeps the old name', async () => {
    const view = await row()
    await view.get('[data-test=username-change]').trigger('click')
    await view.get('[data-test=username-input]').setValue('citra.k')
    await view.get('[data-test=username-change-cancel]').trigger('click')
    expect(view.find('[data-test=username-change-form]').exists()).toBe(false)
    expect(view.get('[data-test=username-current]').text()).toBe('citra')
    expect(api.postJson).not.toHaveBeenCalled()
  })

  it('a save Yosan does not answer shows the error and keeps the box open', async () => {
    vi.mocked(api.postJson).mockRejectedValue(new TypeError('Failed to fetch'))
    const view = await row()
    await changeTo(view, 'citra.k')
    expect(view.get('[data-test=username-row-problem]').text()).toBe("Yosan can't be reached right now.")
    expect(typedName(view)).toBe('citra.k')
  })
})
