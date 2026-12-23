// The code email's "Report it" page (D97): anyone may open it; it takes the token from
// after the # off the address bar, asks what happened, and posts both; it thanks with the
// report's reference; a used, expired or made-up link says it's gone; a refusal or Yosan
// out of reach keeps the form to send again; and while reports are off it says reporting
// isn't open.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import App from '@/App.vue'
import { reportTokenFrom } from '@/lib/codeReport'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postFromPage: vi.fn(),
}))

const TOKEN = 'kH3v-made-up-report-token_9QxZ'
const WHAT_HAPPENED = "I wasn't signing in"
const THANKS = "Thanks: we've paused codes to this address for a day."
const FILED = { status: 'reported', reference: 'K7Q2MX' }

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

async function writeAndSend(app: VueWrapper, text = WHAT_HAPPENED): Promise<void> {
  await app.find('[data-test="report-text"]').setValue(`  ${text}  `)
  await app.find('form').trigger('submit')
  await flushPromises()
}

beforeEach(() => vi.clearAllMocks())

describe('the report page', () => {
  it('takes the token off the address bar and sends nothing until they write', async () => {
    const { app, router } = await openReport()
    expect(router.currentRoute.value.fullPath).toBe('/report')
    expect(api.postFromPage).not.toHaveBeenCalled()
    expect(app.find('[data-test="report-send"]').attributes('disabled')).toBeDefined()
  })

  it('posts the token with what they wrote, trimmed, and thanks', async () => {
    vi.mocked(api.postFromPage).mockResolvedValue(FILED)
    const { app } = await openReport()
    await writeAndSend(app)
    expect(api.postFromPage).toHaveBeenCalledWith('/api/code-reports', { token: TOKEN, text: WHAT_HAPPENED })
    expect(app.text()).toContain(THANKS)
    expect(app.text()).toContain('#K7Q2MX')
  })

  it('says a used or expired link is gone', async () => {
    vi.mocked(api.postFromPage).mockRejectedValue(new ApiError(410, 'report_link_gone'))
    const { app } = await openReport()
    await writeAndSend(app)
    expect(app.text()).toContain('This link was already used, or it has expired.')
    expect(app.text()).not.toContain(THANKS)
  })

  it('shows the sign-in page to nobody: a signed-out visitor sees only the report', async () => {
    const { app } = await openReport()
    expect(app.text()).not.toContain('Sign in with Telegram')
  })

  it('takes a second link opened in the same tab, and a fresh form with it', async () => {
    vi.mocked(api.postFromPage).mockResolvedValue(FILED)
    const { app, router } = await openReport()
    await writeAndSend(app)
    await router.push('/report#a-second-token')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/report')
    await writeAndSend(app, 'Again')
    expect(vi.mocked(api.postFromPage).mock.calls[1]).toEqual([
      '/api/code-reports',
      { token: 'a-second-token', text: 'Again' },
    ])
  })

  it('keeps the form with the same token when Yosan is out of reach', async () => {
    vi.mocked(api.postFromPage).mockRejectedValueOnce(new TypeError('Failed to fetch'))
    vi.mocked(api.postFromPage).mockResolvedValueOnce(FILED)
    const { app } = await openReport()
    await writeAndSend(app)
    expect(app.text()).not.toContain(THANKS)
    await app.find('form').trigger('submit')
    await flushPromises()
    expect(vi.mocked(api.postFromPage).mock.calls.map((call) => call[1])).toEqual([
      { token: TOKEN, text: WHAT_HAPPENED },
      { token: TOKEN, text: WHAT_HAPPENED },
    ])
    expect(app.text()).toContain(THANKS)
  })

  it('says a card number is refused, and keeps the form', async () => {
    vi.mocked(api.postFromPage).mockRejectedValue(new ApiError(422, 'sensitive_number'))
    const { app } = await openReport()
    await writeAndSend(app)
    expect(app.find('[role="alert"]').exists()).toBe(true)
    expect(app.find('form').exists()).toBe(true)
  })

  it("says reporting isn't open while reports are off", async () => {
    vi.mocked(api.postFromPage).mockRejectedValue(new ApiError(404, 'Not Found'))
    const { app } = await openReport()
    await writeAndSend(app)
    expect(app.text()).toContain("Reporting codes isn't open yet")
    expect(app.text()).not.toContain(THANKS)
  })
})

describe('reportTokenFrom', () => {
  it('reads what follows the #, and nothing without one', () => {
    expect(reportTokenFrom(`#${TOKEN}`)).toBe(TOKEN)
    expect(reportTokenFrom('')).toBe('')
  })
})
