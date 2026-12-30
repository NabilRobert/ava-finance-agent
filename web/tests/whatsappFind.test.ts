// WhatsApp easy to find and start, with no number to save: signed-out pages offer "Chat on
// WhatsApp" with a greeting typed in, only while Yosan has a number; Account's connected row
// opens the chat. Every wa.me link is Yosan's (src/ava/whatsapp/connect.py); the page only adds
// a greeting (lib/whatsapp.ts).
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import WhatsAppRow from '@/components/account/WhatsAppRow.vue'
import SignIn from '@/components/signin/SignIn.vue'
import { i18n } from '@/i18n'
import * as api from '@/lib/api'
import { withTypedText } from '@/lib/whatsapp'
import PublicAboutPage from '@/pages/PublicAboutPage.vue'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

const CHAT = 'https://wa.me/628000000001'
const ON = { is_on: true, chat_link: CHAT }
const OFF = { is_on: false, chat_link: null }
const GREETING = `${CHAT}?text=Hi%20Yosan`

beforeEach(() => vi.clearAllMocks())

async function row(state: object): Promise<VueWrapper> {
  vi.mocked(api.getJson).mockResolvedValue(state)
  const view = mount(WhatsAppRow)
  await flushPromises()
  return view
}

describe('WhatsApp on Account', () => {
  it('once connected, offers Open chat with Yosan’s plain chat link beside Disconnect', async () => {
    const view = await row({ ...ON, connected_at: '2026-12-19T10:00:00+00:00' })
    const open = view.get('[data-test=whatsapp-open-chat]')
    expect(open.attributes('href')).toBe(CHAT)
    expect(open.attributes('target')).toBe('_blank')
    expect(open.element.parentElement).toBe(view.get('[data-test=whatsapp-disconnect]').element.parentElement)
  })

  it('offers no Open chat before WhatsApp is connected', async () => {
    const view = await row({ ...ON, connected_at: null })
    expect(view.find('[data-test=whatsapp-open-chat]').exists()).toBe(false)
  })
})

async function openSignIn(emailSiteKey: string | null, isSignUpOn: boolean): Promise<VueWrapper> {
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const page = mount(SignIn, {
    props: { botId: '42', botUsername: 'ava_bot', emailSiteKey, isSignUpOn },
    global: { plugins: [router] },
  })
  await flushPromises()
  return page
}

const chatLink = (page: VueWrapper) => page.find('[data-test=chat-link]')

describe('Chat on WhatsApp on the sign-in page', () => {
  it('shows Chat on WhatsApp only while Yosan has a number', async () => {
    vi.mocked(api.getJson).mockResolvedValue(OFF)
    const page = await openSignIn(null, false)
    expect(api.getJson).toHaveBeenCalledWith('/api/whatsapp/chat')
    expect(chatLink(page).exists()).toBe(false)
  })

  it('opens Yosan’s chat with a greeting typed in, in a new tab', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ON)
    const link = chatLink(await openSignIn(null, false))
    expect(link.attributes('href')).toBe(GREETING)
    expect([link.attributes('target'), link.attributes('rel')]).toEqual(['_blank', 'noopener noreferrer'])
  })

  // Most people new to Yosan come from WhatsApp, so it comes first; Telegram's own /web steps
  // stay right under Telegram.
  it.each([
    ['email on', 'site-key'],
    ['email off', null],
  ])('with %s, puts Chat on WhatsApp above Telegram, and Telegram above its steps', async (_, siteKey) => {
    window.turnstile = { render: () => 'widget', reset: () => undefined, remove: () => undefined }
    vi.mocked(api.getJson).mockResolvedValue(ON)
    const page = await openSignIn(siteKey, false)
    const order = page
      .findAll('[data-test=chat-on-whatsapp], [data-test=telegram-sign-in], [data-test=bot-steps]')
      .map((found) => found.attributes('data-test'))
    expect(order).toEqual(['chat-on-whatsapp', 'telegram-sign-in', 'bot-steps'])
    delete window.turnstile
  })

  it('shows nothing of WhatsApp when its chat link cannot be read', async () => {
    vi.mocked(api.getJson).mockRejectedValue(new api.ApiError(502, 'Ava answered with an error page'))
    const page = await openSignIn(null, false)
    expect(page.find('[data-test=chat-on-whatsapp]').exists()).toBe(false)
  })

  it('with the choice on, offers it on the choice, not once a way is picked', async () => {
    window.turnstile = { render: () => 'widget', reset: () => undefined, remove: () => undefined }
    vi.mocked(api.getJson).mockResolvedValue(ON)
    const page = await openSignIn('site-key', true)
    expect(chatLink(page).attributes('href')).toBe(GREETING)
    await page.get('[data-test=choose-sign-in]').trigger('click')
    await flushPromises()
    expect(chatLink(page).exists()).toBe(false)
    // Someone who already chats finds the way to a sign-in link under "Already chat with Yosan?"
    expect(page.get('[data-test=sign-in-whatsapp]').attributes('href')).toBe(`${CHAT}?text=web`)
    delete window.turnstile
  })
})

async function publicAbout(signedIn: boolean | null): Promise<VueWrapper> {
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/about')
  const page = mount(PublicAboutPage, { props: { signedIn }, global: { plugins: [router] } })
  await flushPromises()
  return page
}

describe('Chat on WhatsApp on the public About', () => {
  it('is offered to someone signed out while Yosan has a number', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ON)
    expect(chatLink(await publicAbout(false)).attributes('href')).toBe(GREETING)
  })

  it('takes the chats’ names from the page’s language', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ON)
    const english = i18n.global.getLocaleMessage('en')
    const chats = { ...english.whatsapp.chats, both: 'WhatsApp / Telegram' }
    i18n.global.setLocaleMessage('en', { ...english, whatsapp: { ...english.whatsapp, chats } })
    const page = await publicAbout(false)
    i18n.global.setLocaleMessage('en', english)
    expect(page.text()).toContain('Yosan is on WhatsApp / Telegram and the web.')
  })

  it('is named among the chats while Yosan has a number, and only then', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ON)
    const named = (await publicAbout(false)).text()
    expect(named).toContain('Yosan is on WhatsApp, Telegram and the web.')
    expect(named).toContain('On WhatsApp, Telegram or the web, in your own words.')
    vi.mocked(api.getJson).mockRejectedValue(new Error('offline'))
    expect((await publicAbout(false)).text()).toContain('Yosan is on Telegram and the web.')
  })

  // A WhatsApp no account knows would open a second account in the chat.
  it('is not offered to someone signed in and waiting', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ON)
    expect(chatLink(await publicAbout(true)).exists()).toBe(false)
  })

  it('is not offered while it is not known whether they are signed in', async () => {
    vi.mocked(api.getJson).mockResolvedValue(ON)
    expect(chatLink(await publicAbout(null)).exists()).toBe(false)
  })
})

it('types a greeting into the chat link with each space as %20', () => {
  expect(withTypedText(CHAT, 'こんにちは Yosan & co')).toBe(
    `${CHAT}?text=%E3%81%93%E3%82%93%E3%81%AB%E3%81%A1%E3%81%AF%20Yosan%20%26%20co`,
  )
})
