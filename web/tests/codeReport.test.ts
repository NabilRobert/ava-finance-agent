// The code email's "Report it" page (D97): anyone may open it, it posts the token from
// after the # and takes it off the address bar, it thanks for every answer the server
// gives (the server answers used, expired and made-up tokens alike), and only Yosan out
// of reach shows a retry.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as api from '@/lib/api'
import App from '@/App.vue'
import { reportTokenFrom } from '@/lib/codeReport'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postFromPage: vi.fn(),
}))

const TOKEN = 'kH3v-made-up-report-token_9QxZ'
const THANKS = "Thanks: we've paused codes to this address for a day."

async function openReport(hash = `#${TOKEN}`) {
  vi.mocked(api.getJson).mockResolvedValue({ signed_in: false, bot_username: 'ava_bot', bot_id: '42' })
  const router = createAvaRouter(createMemoryHistory())
  await router.push(`/report${hash}`)
  const app = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  await vi.dynamicImportSettled()
  await flushPromises()
  return { app, router }
}

beforeEach(() => vi.clearAllMocks())

describe('the report page', () => {
  it('posts the token from after the # and thanks', async () => {
    vi.mocked(api.postFromPage).mockResolvedValue({ status: 'reported' })
    const { app } = await openReport()
    expect(api.postFromPage).toHaveBeenCalledWith('/api/code-reports', { token: TOKEN })
    expect(app.text()).toContain(THANKS)
  })

  it('takes the token off the address bar', async () => {
    vi.mocked(api.postFromPage).mockResolvedValue({ status: 'reported' })
    const { router } = await openReport()
    expect(router.currentRoute.value.fullPath).toBe('/report')
  })

  it('shows the sign-in page to nobody: a signed-out visitor sees only the thanks', async () => {
    vi.mocked(api.postFromPage).mockResolvedValue({ status: 'reported' })
    const { app } = await openReport()
    expect(app.text()).not.toContain('Sign in with Telegram')
  })

  it('posts a second link opened in the same tab, and takes it off the address bar', async () => {
    vi.mocked(api.postFromPage).mockResolvedValue({ status: 'reported' })
    const { router } = await openReport()
    await router.push('/report#a-second-token')
    await flushPromises()
    expect(vi.mocked(api.postFromPage).mock.calls).toEqual([
      ['/api/code-reports', { token: TOKEN }],
      ['/api/code-reports', { token: 'a-second-token' }],
    ])
    expect(router.currentRoute.value.fullPath).toBe('/report')
  })

  it('thanks the same with no token at all', async () => {
    vi.mocked(api.postFromPage).mockResolvedValue({ status: 'reported' })
    const { app } = await openReport('')
    expect(api.postFromPage).toHaveBeenCalledWith('/api/code-reports', { token: '' })
    expect(app.text()).toContain(THANKS)
  })

  it('offers a retry with the same token when Yosan is out of reach', async () => {
    vi.mocked(api.postFromPage).mockRejectedValueOnce(new TypeError('Failed to fetch'))
    vi.mocked(api.postFromPage).mockResolvedValueOnce({ status: 'reported' })
    const { app } = await openReport()
    expect(app.text()).not.toContain(THANKS)
    const retry = app.findAll('button').find((button) => button.text() === 'Try again')
    await retry?.trigger('click')
    await flushPromises()
    expect(vi.mocked(api.postFromPage).mock.calls).toEqual([
      ['/api/code-reports', { token: TOKEN }],
      ['/api/code-reports', { token: TOKEN }],
    ])
    expect(app.text()).toContain(THANKS)
  })
})

describe('reportTokenFrom', () => {
  it('reads what follows the #, and nothing without one', () => {
    expect(reportTokenFrom(`#${TOKEN}`)).toBe(TOKEN)
    expect(reportTokenFrom('')).toBe('')
  })
})
