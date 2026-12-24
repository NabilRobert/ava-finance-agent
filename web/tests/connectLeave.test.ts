// The way out of Connect Telegram (bug 111): sign out keeps the sign-up, cancel deletes it
// after a confirm, and each says what it does in every language.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ConnectLeave from '@/components/signin/ConnectLeave.vue'
import emailEn from '@/i18n/en/email'
import emailId from '@/i18n/id/email'
import emailJa from '@/i18n/ja/email'
import * as api from '@/lib/api'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  postJson: vi.fn(),
  deleteJson: vi.fn(),
}))

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(api.postJson).mockResolvedValue({ status: 'signed_out' })
  vi.mocked(api.deleteJson).mockResolvedValue({ status: 'cancelled' })
})

async function openLeave(): Promise<VueWrapper> {
  const page = mount(ConnectLeave)
  await flushPromises()
  return page
}

describe('leaving Connect Telegram', () => {
  it('signs out and keeps the sign-up', async () => {
    const page = await openLeave()
    await page.get('[data-test=sign-out]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/logout')
    expect(api.deleteJson).not.toHaveBeenCalled()
    expect(page.emitted('left')).toHaveLength(1)
  })

  it('cancels the sign-up only after the confirm', async () => {
    const page = await openLeave()
    await page.get('[data-test=cancel-signup]').trigger('click')
    expect(api.deleteJson).not.toHaveBeenCalled()
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(api.deleteJson).toHaveBeenCalledWith('/api/signup')
    expect(page.emitted('left')).toHaveLength(1)
  })

  it('stays, and says so, when the cancel fails', async () => {
    vi.mocked(api.deleteJson).mockRejectedValue(new Error('offline'))
    const page = await openLeave()
    await page.get('[data-test=cancel-signup]').trigger('click')
    await page.get('[data-test=confirm]').trigger('click')
    await flushPromises()
    expect(page.emitted('left')).toBeUndefined()
    expect(page.get('[role=alert]').text()).toContain("couldn't be cancelled")
  })

  it('says how many days a signed-out sign-up is kept', async () => {
    const page = await openLeave()
    expect(page.text()).toContain('keeps your sign-up for 7 days')
  })

  it('has the same words in every language', () => {
    const keys = [emailId, emailEn, emailJa].map((words) => Object.keys(words.email.connect.leave).sort())
    expect(keys[0]).toEqual(keys[1])
    expect(keys[2]).toEqual(keys[1])
  })
})
