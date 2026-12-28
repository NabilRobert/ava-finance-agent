// Sign in as the first screen, with "Chat on WhatsApp" (web sign-up off, as live), scrolled by
// up to 153px on phones (bug 162). The fit itself is measured in a real browser at every size
// signInFits.test.ts lists (e2e/specs/signInFit.spec.ts); these pin the pieces that make room,
// and that with no WhatsApp number the screen is as it was.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import * as api from '@/lib/api'
import ChatOnWhatsApp from '@/components/signin/ChatOnWhatsApp.vue'
import SignIn from '@/components/signin/SignIn.vue'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
}))

const CHAT_LINK = 'https://wa.me/628000000001'

beforeEach(() => {
  window.turnstile = { render: () => 'widget', reset: () => undefined, remove: () => undefined }
})

// `chatLink` null: Yosan has no WhatsApp number, as /api/whatsapp/chat says.
async function firstScreen(chatLink: string | null): Promise<VueWrapper> {
  vi.mocked(api.getJson).mockResolvedValue({ is_on: chatLink !== null, chat_link: chatLink })
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const page = mount(SignIn, {
    props: { botId: '42', botUsername: 'ava_bot', emailSiteKey: 'site-key', isSignUpOn: false },
    global: { plugins: [router] },
    attachTo: document.body,
  })
  await flushPromises()
  return page
}

describe('Sign in with Chat on WhatsApp', () => {
  it("leaves out the phone header's demo, and on a short phone its headline", async () => {
    const page = await firstScreen(CHAT_LINK)
    expect(page.find('[data-test=chat-on-whatsapp]').exists()).toBe(true)
    expect(page.find('[data-test=phone-demo]').exists()).toBe(false)
    expect(page.get('[data-test=phone-headline]').classes()).toContain('short:sr-only')
  })

  it('says in one line that someone new signs up in the chat, on a short phone too', async () => {
    const note = (await firstScreen(CHAT_LINK)).get('[data-test=chat-on-whatsapp] span')
    expect(note.text()).toBe('New to Yosan? Sign up right in the chat.')
    expect(note.classes()).toContain('short:md:hidden')
    expect(note.classes()).not.toContain('short:hidden')
  })

  it('offers someone with an account a sign-in link on WhatsApp in the fold', async () => {
    const page = await firstScreen(CHAT_LINK)
    const getLink = page.get('[data-test=bot-steps] [data-test=sign-in-whatsapp]')
    expect(getLink.attributes('href')).toBe(`${CHAT_LINK}?text=web`)
  })

  it('drops the "or" line from mid height down and tightens a short desktop\'s card', async () => {
    const page = await firstScreen(CHAT_LINK)
    expect(page.get('[data-test=or-line]').classes()).toEqual(expect.arrayContaining(['mid:hidden', 'short:hidden']))
    expect(page.get('[data-test=welcome-card]').classes()).toContain('short:md:p-4')
  })
})

describe('Sign in while Yosan has no WhatsApp number', () => {
  it('keeps the demo, the headline, the "or" line and the card as they were', async () => {
    const page = await firstScreen(null)
    expect(page.find('[data-test=chat-on-whatsapp]').exists()).toBe(false)
    expect(page.find('[data-test=phone-demo]').exists()).toBe(true)
    expect(page.get('[data-test=phone-headline]').classes()).not.toContain('short:sr-only')
    expect(page.get('[data-test=or-line]').classes()).not.toContain('mid:hidden')
    expect(page.get('[data-test=welcome-card]').classes()).toContain('short:md:p-5')
    expect(page.find('[data-test=sign-in-whatsapp]').exists()).toBe(false)
  })
})

describe('Chat on WhatsApp elsewhere (the public About)', () => {
  it('keeps the full note, which also says to send "web", and drops it on a short screen', () => {
    const router = createAvaRouter(createMemoryHistory())
    const chat = mount(ChatOnWhatsApp, { props: { link: CHAT_LINK }, global: { plugins: [router] } })
    const note = chat.get('span')
    expect(note.text()).toContain('“web”')
    expect(note.classes()).toContain('short:hidden')
  })
})
