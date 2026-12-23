// The sign-in screens fit the screen with no page scroll: the bot's /web steps fold behind
// "Already use the bot?" while email leads, and every screen's foot credits who made Yosan.
// The fit itself is checked by hand at 375x667, 390x844, 1280x720 and 1440x900 (jsdom has
// no layout); these pin the pieces that make it fit.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import SignIn from '@/components/signin/SignIn.vue'
import WelcomeFooter from '@/components/signin/WelcomeFooter.vue'
import { MAKER } from '@/lib/maker'
import { createAvaRouter } from '@/router'

beforeEach(() => {
  window.turnstile = { render: () => 'widget', reset: () => undefined, remove: () => undefined }
})

async function signInPage(emailSiteKey: string | null): Promise<VueWrapper> {
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const page = mount(SignIn, {
    props: { botId: '42', botUsername: 'ava_bot', emailSiteKey },
    global: { plugins: [router] },
    attachTo: document.body, // isVisible reads the computed style, which needs the document
  })
  await flushPromises()
  return page
}

describe('the sign-in page', () => {
  it("keeps the bot's steps folded while email leads, until asked", async () => {
    const page = await signInPage('site-key')
    const toggle = page.get('[data-test=bot-help]')
    const steps = page.get('[data-test=bot-steps]')
    expect(toggle.attributes('aria-controls')).toBe(steps.attributes('id'))
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(steps.isVisible()).toBe(false)
    await toggle.trigger('click')
    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(steps.isVisible()).toBe(true)
  })

  it("shows the bot's steps at once when Telegram is the only way in", async () => {
    const page = await signInPage(null)
    expect(page.find('[data-test=bot-help]').exists()).toBe(false)
    expect(page.get('[data-test=bot-steps]').isVisible()).toBe(true)
  })
})

describe('the foot of the sign-in screens', () => {
  it('credits the maker with a link to their site that opens apart', async () => {
    const router = createAvaRouter(createMemoryHistory())
    const foot = mount(WelcomeFooter, { global: { plugins: [router] } })
    const link = foot.get('[data-test=made-by] a')
    expect(link.text()).toBe(MAKER.name)
    expect(link.attributes()).toMatchObject({ href: MAKER.url, target: '_blank', rel: 'noopener noreferrer' })
  })

  it('links to What is Yosan, the page the sign-in email points to', async () => {
    const router = createAvaRouter(createMemoryHistory())
    const foot = mount(WelcomeFooter, { global: { plugins: [router] } })
    await router.isReady()
    expect(foot.get('[data-test=about-link]').attributes('href')).toBe('/about')
    expect(foot.get('[data-test=about-link]').text()).toBe('What is Yosan?')
  })
})
