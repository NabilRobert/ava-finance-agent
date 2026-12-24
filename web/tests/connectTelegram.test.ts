// Connect Telegram (D73, D83; boards ConnectTelegram, ConnectTelegramDone): a one-time link
// to the bot, a wait while the bot asks, the Telegram it now has, and a new link once the
// old one runs out or couldn't be made; the link for another device (bug 113), a way out
// (bug 111), and leaving once another tab is signed in as someone else (bug 118).
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ConnectTelegram from '@/components/signin/ConnectTelegram.vue'
import * as api from '@/lib/api'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const LINK = { url: 'https://t.me/ava_bot?start=connect_abc', minutes: 5 }
const STILL_WAITING = { signed_in: true, status: 'pending' }
const LET_IN = { signed_in: true, status: 'approved', display_name: 'Rina Wulandari', username: 'rinawu' }

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers()
  vi.mocked(api.postJson).mockResolvedValue(LINK)
  vi.mocked(api.getJson).mockResolvedValue(STILL_WAITING)
})
afterEach(() => vi.useRealTimers())

async function openConnect(): Promise<VueWrapper> {
  const page = mount(ConnectTelegram)
  await flushPromises()
  return page
}

describe('connecting Telegram', () => {
  it("opens the bot with the server's one-time link", async () => {
    const page = await openConnect()
    expect(api.postJson).toHaveBeenCalledWith('/api/account/telegram')
    expect(page.get('[data-test=open-telegram]').attributes('href')).toBe(LINK.url)
    expect(page.text()).toContain('The link works for 5 minutes')
  })

  // Leaving for "What is Yosan?" would drop the link being waited on (bug 95).
  it('has no "What is Yosan?" in its foot', async () => {
    const page = await openConnect()
    expect(page.find('[data-test=about-link]').exists()).toBe(false)
  })

  it('shows the wait once the link is opened', async () => {
    const page = await openConnect()
    expect(page.find('[data-test=connect-waiting]').exists()).toBe(false)
    await page.get('[data-test=open-telegram]').trigger('click')
    expect(page.find('[data-test=connect-waiting]').exists()).toBe(true)
  })

  // Bug 121: the QR code, Copy link and the rest reach the bot with no click on this page.
  it('moves on when the bot lets the account in, with no click on Open Telegram', async () => {
    const page = await openConnect()
    vi.mocked(api.getJson).mockResolvedValue(LET_IN)
    await vi.advanceTimersByTimeAsync(3_000)
    expect(api.getJson).toHaveBeenCalledWith('/api/me')
    expect(page.get('[data-test=connect-done]').text()).toContain('Rina Wulandari')
  })

  it('stops asking once the link runs out, with no click on Open Telegram', async () => {
    await openConnect()
    await vi.advanceTimersByTimeAsync(5 * 60_000)
    const asked = vi.mocked(api.getJson).mock.calls.length
    await vi.advanceTimersByTimeAsync(30_000)
    expect(vi.mocked(api.getJson).mock.calls.length).toBe(asked)
  })

  it('says whose Telegram it is once the bot lets the account in', async () => {
    const page = await openConnect()
    await page.get('[data-test=open-telegram]').trigger('click')
    vi.mocked(api.getJson).mockResolvedValue(LET_IN)
    await vi.advanceTimersByTimeAsync(3_000)
    expect(page.get('[data-test=connect-done]').text()).toContain('Connected asRina Wulandari@rinawu')
    await page.get('[data-test=connect-done] button').trigger('click')
    expect(page.emitted('connected')).toHaveLength(1)
  })

  // Bug 113: a laptop without the app gets the same link as a QR code and to copy, and
  // only while it works.
  it('offers the link for another device while it works, and hides it once expired', async () => {
    const page = await openConnect()
    expect(page.get('[data-test=connect-elsewhere]').text()).toContain('/start connect_abc')
    await vi.advanceTimersByTimeAsync(5 * 60_000)
    expect(page.find('[data-test=connect-elsewhere]').exists()).toBe(false)
  })

  // Bug 116: cancelled or signed out in another tab, this tab's link is dead.
  it('stops asking and leaves once the session is gone', async () => {
    const page = await openConnect()
    await page.get('[data-test=open-telegram]').trigger('click')
    vi.mocked(api.getJson).mockResolvedValue({ signed_in: false })
    await vi.advanceTimersByTimeAsync(3_000)
    expect(page.emitted('left')).toHaveLength(1)
    const asked = vi.mocked(api.getJson).mock.calls.length
    await vi.advanceTimersByTimeAsync(30_000)
    expect(vi.mocked(api.getJson).mock.calls.length).toBe(asked)
  })

  // Bug 118: another tab used a /web link, so this browser is now someone else's session.
  it('stops asking and leaves once another tab signs in as someone else', async () => {
    const page = mount(ConnectTelegram, { props: { sessionKey: 'pending-session' } })
    await flushPromises()
    await page.get('[data-test=open-telegram]').trigger('click')
    vi.mocked(api.getJson).mockResolvedValue({ ...STILL_WAITING, csrf_token: 'pending-session' })
    await vi.advanceTimersByTimeAsync(3_000)
    expect(page.emitted('left')).toBeUndefined() // the same session keeps waiting
    vi.mocked(api.getJson).mockResolvedValue({ ...LET_IN, csrf_token: 'main-session' })
    await vi.advanceTimersByTimeAsync(3_000)
    expect(page.emitted('left')).toHaveLength(1)
    expect(page.find('[data-test=connect-done]').exists()).toBe(false) // not "connected as"
  })

  // Bug 111: the page always has a way out.
  it('has sign out and cancel sign-up under it', async () => {
    const page = await openConnect()
    expect(page.find('[data-test=connect-leave]').exists()).toBe(true)
  })

  it('offers a new link once the old one runs out, and stops asking', async () => {
    const page = await openConnect()
    await page.get('[data-test=open-telegram]').trigger('click')
    await vi.advanceTimersByTimeAsync(5 * 60_000)
    expect(page.text()).toContain('The link has expired')
    const asked = vi.mocked(api.getJson).mock.calls.length
    await vi.advanceTimersByTimeAsync(30_000)
    expect(vi.mocked(api.getJson).mock.calls.length).toBe(asked)
    await page.get('[data-test=new-link]').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledTimes(2)
    expect(page.find('[data-test=open-telegram]').exists()).toBe(true)
  })

  it("offers to try again when the link couldn't be made", async () => {
    vi.mocked(api.postJson).mockRejectedValueOnce(new Error('offline'))
    const page = await openConnect()
    expect(page.text()).toContain("The link couldn't be made")
    await page.get('[data-test=new-link]').trigger('click')
    await flushPromises()
    expect(page.find('[data-test=open-telegram]').exists()).toBe(true)
  })
})
