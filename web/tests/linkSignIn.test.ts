// The /web link's page (D77, boards LinkCode, LinkCodeWrong, LinkGone): opening it spends
// nothing, the code from the chat signs in, and a wrong code or a dead link says what next.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import SignIn from '@/components/signin/SignIn.vue'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  previewLink: vi.fn(),
  loginWithLink: vi.fn(),
}))

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(api.getJson).mockResolvedValue({ is_on: false, chat_link: null }) // no WhatsApp number
})

const LINK = '/#signin=abcDEF123_-abcDEF123_-abcDEF12'
const RINA = { display_name: 'Rina Wulandari', username: 'rinawu', tries_left: 5, code_digits: 6, minutes: 5 }

async function openLink(): Promise<{ page: ReturnType<typeof mount>; router: ReturnType<typeof createAvaRouter> }> {
  const router = createAvaRouter(createMemoryHistory())
  await router.push(LINK)
  const page = mount(SignIn, { props: { botId: '42', botUsername: 'ava_bot' }, global: { plugins: [router] } })
  await flushPromises()
  return { page, router }
}

async function typeCode(page: ReturnType<typeof mount>, code: string): Promise<void> {
  const boxes = page.findAll('[role=group] input')
  for (const [index, digit] of [...code].entries()) await boxes[index]?.setValue(digit)
  await flushPromises()
}

describe('a sign-in link from a chat', () => {
  it('says whose it is, asks for the code, and takes the token off the address bar', async () => {
    vi.mocked(api.previewLink).mockResolvedValue(RINA)
    const { page, router } = await openLink()
    expect(page.get('[data-test=link-person]').text()).toContain('Signing in asRina Wulandari@rinawu')
    expect(page.findAll('[role=group] input')).toHaveLength(6)
    expect(page.text()).toContain('for 5 minutes')
    expect(router.currentRoute.value.hash).toBe('')
    expect(api.loginWithLink).not.toHaveBeenCalled() // opening the page spends nothing
  })

  // The token is off the address bar, so leaving for "What is Yosan?" would lose it (bug 95).
  it('signed out, warns of no switch and keeps its main button for signing in', async () => {
    const { page } = await openLink()
    expect(page.find('[data-test=switch-warning]').exists()).toBe(false)
    expect(page.find('[data-test=keep-session]').exists()).toBe(false)
    expect(page.get('[data-test=link-submit]').classes()).toContain('btn-primary')
  })

  it('has no "What is Yosan?" in its foot', async () => {
    const { page } = await openLink()
    expect(page.find('[data-test=about-link]').exists()).toBe(false)
  })

  it('signs in with the token and the code once every box is filled', async () => {
    vi.mocked(api.previewLink).mockResolvedValue(RINA)
    vi.mocked(api.loginWithLink).mockResolvedValue({ status: 'approved', csrf_token: 'x' })
    const { page } = await openLink()
    await typeCode(page, '482931')
    expect(api.loginWithLink).toHaveBeenCalledWith('abcDEF123_-abcDEF123_-abcDEF12', '482931')
    expect(page.emitted('signed-in')).toHaveLength(1)
  })

  it('says how many tries are left after a wrong code, and empties the boxes', async () => {
    vi.mocked(api.previewLink).mockResolvedValue(RINA)
    vi.mocked(api.loginWithLink).mockRejectedValue(new ApiError(401, 'wrong', { tries_left: 3 }))
    const { page } = await openLink()
    await typeCode(page, '000000')
    expect(page.text()).toContain('That code is wrong. 3 tries left.')
    expect(page.get('[role=group] input').attributes('aria-invalid')).toBe('true')
    expect(page.emitted('signed-in')).toBeUndefined()
  })

  it('shows the way to a new link when the link is already used', async () => {
    vi.mocked(api.previewLink).mockRejectedValue(new ApiError(410, 'gone'))
    const { page } = await openLink()
    expect(page.find('[data-test=link-gone]').exists()).toBe(true)
    expect(page.find('[role=group]').exists()).toBe(false)
  })

  it('a dead link names no one chat, and asks for a new link on WhatsApp too', async () => {
    vi.mocked(api.previewLink).mockRejectedValue(new ApiError(410, 'gone'))
    vi.mocked(api.getJson).mockResolvedValue({ is_on: true, chat_link: 'https://wa.me/628000000001' })
    const { page } = await openLink()
    expect(page.text()).toContain('in the chat this link came from')
    const link = page.get('[data-test=link-again-whatsapp]')
    expect(link.attributes('href')).toBe('https://wa.me/628000000001?text=web')
  })

  it('a dead link offers no WhatsApp while Yosan has no number', async () => {
    vi.mocked(api.previewLink).mockRejectedValue(new ApiError(410, 'gone'))
    const { page } = await openLink()
    expect(page.find('[data-test=link-again-whatsapp]').exists()).toBe(false)
  })

  it('shows the way to a new link when the last try runs out', async () => {
    vi.mocked(api.previewLink).mockResolvedValue({ ...RINA, tries_left: 1 })
    vi.mocked(api.loginWithLink).mockRejectedValue(new ApiError(410, 'gone'))
    const { page } = await openLink()
    await typeCode(page, '000000')
    expect(page.find('[data-test=link-gone]').exists()).toBe(true)
  })
})
