// The daily summary's row on Account (D42): it shows the saved setting and saves changes.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import DailySummaryRow from '@/components/account/DailySummaryRow.vue'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

async function row(saved: { is_enabled: boolean; at: string }) {
  vi.mocked(api.getJson).mockResolvedValue(saved)
  const view = mount(DailySummaryRow)
  await flushPromises()
  return view
}

beforeEach(() => vi.clearAllMocks())

describe('the daily summary on Account', () => {
  it('shows the saved time while it is on', async () => {
    const view = await row({ is_enabled: true, at: '00:01' })
    expect((view.get('[data-test=summary-time]').element as HTMLInputElement).value).toBe('00:01')
  })

  it('turning it off saves that and hides the time', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ is_enabled: false, at: '00:01' })
    const view = await row({ is_enabled: true, at: '00:01' })
    await view.get('[role=radio][aria-checked=false]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/daily-summary', { is_enabled: false })
    expect(view.find('[data-test=summary-time]').exists()).toBe(false)
  })

  it('a new time is saved', async () => {
    vi.mocked(api.postJson).mockResolvedValue({ is_enabled: true, at: '21:30' })
    const view = await row({ is_enabled: true, at: '00:01' })
    await view.get('[data-test=summary-time]').setValue('21:30')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/daily-summary', { at: '21:30' })
  })
})

describe('the daily summary preview', () => {
  it('shows today so far in the bot’s words, and hides it again', async () => {
    const view = await row({ is_enabled: true, at: '00:01' })
    vi.mocked(api.getJson).mockResolvedValue({ text: 'Today so far · Mon 7 Dec\nNothing noted.' })
    await view.get('[data-test=summary-preview-toggle]').trigger('click')
    await flushPromises()
    expect(api.getJson).toHaveBeenLastCalledWith('/api/daily-summary/preview')
    expect(view.get('[data-test=summary-preview]').text()).toContain('Nothing noted.')
    await view.get('[data-test=summary-preview-toggle]').trigger('click')
    expect(view.find('[data-test=summary-preview]').exists()).toBe(false)
  })
})
