// The sign-in screens fit the screen with no page scroll: the bot's /web steps fold behind
// "Already use the bot?" while email leads, and every screen's foot credits who made Yosan.
// The fit itself is checked in a real browser at 375x667, 375x812, 390x844, 800x600, 1280x690,
// 1280x720, 1440x790, 1470x830, 1512x860 and 1440x900, in id, en and ja and every theme (jsdom
// has no layout; e2e/specs/signInFit.spec.ts measures Sign in as the first screen, as live);
// these pin the pieces that make it fit.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import EmailCode from '@/components/signin/EmailCode.vue'
import SignIn from '@/components/signin/SignIn.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import WelcomeFooter from '@/components/signin/WelcomeFooter.vue'
import { switchLang } from '@/i18n'
import { MAKER } from '@/lib/maker'
import { createAvaRouter } from '@/router'
import styleCss from '@/style.css?raw'

beforeEach(() => {
  window.turnstile = { render: () => 'widget', reset: () => undefined, remove: () => undefined }
})

async function signInPage(emailSiteKey: string | null, isSignUpOn = false): Promise<VueWrapper> {
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const page = mount(SignIn, {
    props: { botId: '42', botUsername: 'ava_bot', emailSiteKey, isSignUpOn },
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

// At 390x844 in id and ja a third line in the foot pushed the sign-in page into a scroll
// (bug 96), so on a phone "What is Yosan?" takes the privacy line's place.
describe('the foot on a 390x844 phone', () => {
  afterEach(() => switchLang('en')) // the other tests read English (setup.ts)

  it.each(['id', 'ja'] as const)(
    'in %s, holds the terms, What is Yosan and the maker, not the privacy line',
    async (lang) => {
      switchLang(lang)
      const foot = (await signInPage('site-key')).get('footer')
      expect(foot.find('a[href="/terms"]').exists()).toBe(true)
      expect(foot.find('[data-test=about-link]').exists()).toBe(true)
      expect(foot.find('[data-test=made-by]').exists()).toBe(true)
      expect(foot.find('[data-test=foot-privacy]').exists()).toBe(false)
    },
  )

  it('shows the privacy line where What is Yosan is left out', () => {
    const router = createAvaRouter(createMemoryHistory())
    const foot = mount(WelcomeFooter, { props: { hidesAboutLink: true }, global: { plugins: [router] } })
    expect(foot.find('[data-test=about-link]').exists()).toBe(false)
    expect(foot.find('[data-test=foot-privacy]').exists()).toBe(true)
  })
})

// A 1440x900 MacBook's Chrome window (1440x790) and a MacBook Air's (1470x830) scrolled by
// up to 113px (bug 101): both are `mid` heights, which kept the full headline, the chips and
// the roomy card that only `short` tightened.
function maxHeightOf(variant: 'mid' | 'short'): number {
  const found = new RegExp(`@custom-variant ${variant} \\(@media \\(max-height: (\\d+)px\\)\\)`).exec(styleCss)
  if (!found) throw new Error(`style.css has no \`${variant}\` height variant: the sign-in screens need it`)
  return Number(found[1])
}

describe('the sign-in page on a laptop', () => {
  it.each([790, 830])('counts a %ipx-high browser window as mid, not short', (height) => {
    expect(height).toBeLessThanOrEqual(maxHeightOf('mid'))
    expect(height).toBeGreaterThan(maxHeightOf('short'))
  })

  it('drops the chips and tightens the headline and card at mid height, as on a short screen', async () => {
    const page = await signInPage('site-key')
    expect(page.get('[data-test=welcome-chips]').classes()).toContain('mid:hidden')
    expect(page.get('[data-test=welcome-headline]').classes()).toEqual(
      expect.arrayContaining(['mid:mt-0', 'mid:text-[40px]']),
    )
    expect(page.get('[data-test=welcome-card]').classes()).toEqual(
      expect.arrayContaining(['mid:md:gap-3.5', 'mid:md:p-6']),
    )
    expect(page.get('[data-test=welcome-column]').classes()).toContain('mid:md:gap-4')
  })

  // Hiding the chips at `mid` while the foot's Terms link still waited for `short` left 761 to
  // 960px desktops with no Terms link at all (bug 103): both must switch at the same height.
  it("shows the foot's Terms link on a desktop wherever the chips go, and always on a phone", async () => {
    const page = await signInPage('site-key')
    const chipClasses = page.get('[data-test=welcome-chips]').classes()
    const chipsGoAt = (['mid', 'short'] as const).find((height) => chipClasses.includes(`${height}:hidden`))
    if (!chipsGoAt) throw new Error('the chips no longer hide at a screen height: update this test')
    const termsClasses = page.get('[data-test=foot-terms]').classes()
    expect(termsClasses).toEqual(expect.arrayContaining(['md:hidden', `${chipsGoAt}:md:flex`]))
    const hidesOnAPhone = termsClasses.filter((name) => /^(?:(?:mid|short):)?hidden$/.test(name))
    expect(hidesOnAPhone).toEqual([])
  })
})

// A 1280x690 window scrolled by 25px and an 800x600 one by 115px (both `short`): the headline
// stayed, the column kept a phone's top padding, and an empty steps row took a gap.
describe('the sign-in page on a short desktop', () => {
  // Dropped from sight only: it stays for screen readers, so the step keeps its h1.
  it('drops the headline, as the card names the step', async () => {
    const page = await signInPage('site-key')
    expect(page.get('[data-test=welcome-headline]').classes()).toContain('short:sr-only')
  })

  // `short:pt-4` is the phone's, but Tailwind puts the height variants after `md`, so it beat
  // `md:pt-0` and pushed the desktop's column down 16px.
  it("gives the column no top padding on a desktop, whatever the phone's short padding", async () => {
    const page = await signInPage('site-key')
    expect(page.get('[data-test=welcome-column]').classes()).toContain('short:md:pt-0')
  })

  it('leaves out the steps row when no step fills it, so it takes no gap', () => {
    const router = createAvaRouter(createMemoryHistory())
    const plain = mount(WelcomeLayout, { global: { plugins: [router] } })
    expect(plain.find('[data-test=welcome-steps]').exists()).toBe(false)
    const withSteps = mount(WelcomeLayout, { slots: { steps: '<ol></ol>' }, global: { plugins: [router] } })
    expect(withSteps.find('[data-test=welcome-steps]').exists()).toBe(true)
  })

  it('tightens the code page on a short screen, where it scrolled at 800x600 in ja', async () => {
    const router = createAvaRouter(createMemoryHistory())
    const sent = { minutes: 5, code_digits: 6 }
    const page = mount(EmailCode, {
      props: { email: 'rina@example.com', sent, siteKey: 'site-key' },
      global: { plugins: [router] },
    })
    await flushPromises()
    expect(page.get('[data-test=code-form]').classes()).toContain('short:gap-2.5')
  })
})

// A 375x812 phone is `mid`, not `short`, and scrolled by up to 28px with the roomy gaps.
describe('the sign-in page on a 375x812 phone', () => {
  it('tightens its gaps from mid height down', async () => {
    const page = await signInPage('site-key')
    expect(page.get('[data-test=welcome-column]').classes()).toContain('mid:gap-5')
    expect(page.get('[data-test=welcome-card] > div:last-child').classes()).toContain('mid:gap-3.5')
  })
})

// With sign-up on, the choice and the Create way come before the form (SignInChoice,
// SignInWays). They sit in the same WelcomeLayout as the sign-in step, so the fit work above
// covers them; these pin that they don't step outside it.
describe('the choice and the Create way', () => {
  // A height typed into a box (h-12, h-[150px]) would stop the card shrinking to the screen.
  // `h-px` is a divider's one-pixel line; a field's own height (h-[52px]) is a control's size,
  // so only the boxes that lay the card out are checked.
  const FIXED_HEIGHT = /(?:^|:)(?:min-)?h-(?:\[|\d)/

  async function stepOf(choice: string | null): Promise<VueWrapper> {
    const page = await signInPage('site-key', true)
    if (choice) await page.get(`[data-test=${choice}]`).trigger('click')
    return page
  }

  // Measured in Chrome with the built CSS (id, en, ja, 5 themes, 23 sizes): the switch row
  // made the Sign in way scroll on phones and at 800x600 until these two made room.
  it.each([
    ['the Create way', 'choose-sign-up'],
    ['the Sign in way', 'choose-sign-in'],
  ])('%s is compact after the choice, which showed the headline and the demo', async (_name, choice) => {
    const page = await stepOf(choice)
    expect(page.getComponent(WelcomeLayout).props('compact')).toBe(true)
    expect(page.get('[data-test=or-line]').classes()).toContain('short:hidden')
  })

  // Measured in Chrome: the points made a 667px phone and an 844x390 sideways one scroll,
  // while a short desktop (800x600, 1280x690) has room for them under the lead line.
  it('keeps only the lead line of what Yosan is on a short phone and a sideways one', async () => {
    const page = await stepOf(null)
    const points = page.get('[data-test=what-yosan-is-points]').classes()
    expect(points).toEqual(expect.arrayContaining(['short:max-md:hidden', 'low:hidden']))
    expect(points).not.toContain('short:hidden')
    expect(page.get('[data-test=what-yosan-is] p').classes().join(' ')).not.toMatch(/hidden/)
  })

  it('keeps the headline and the demo on the choice itself', async () => {
    const page = await stepOf(null)
    expect(page.getComponent(WelcomeLayout).props('compact')).toBeFalsy()
  })

  it.each([
    ['the choice', null],
    ['the Create way', 'choose-sign-up'],
    ['the Sign in way', 'choose-sign-in'],
  ])('%s sits in the welcome layout, with its foot and no fixed heights', async (_name, choice) => {
    const page = await stepOf(choice)
    expect(page.findAllComponents(WelcomeLayout)).toHaveLength(1)
    const foot = page.get('footer')
    expect(foot.find('a[href="/terms"]').exists()).toBe(true)
    expect(foot.find('[data-test=about-link]').exists()).toBe(true)
    // the card names the step, so a short desktop drops the headline from sight, as before
    expect(page.get('[data-test=welcome-headline]').classes()).toContain('short:sr-only')
    const cardClasses = page
      .get('[data-test=welcome-card]')
      .findAll('div')
      .flatMap((part) => part.classes())
    expect(cardClasses.filter((name) => FIXED_HEIGHT.test(name))).toEqual([])
  })

  it.each(['choose-sign-up', 'choose-sign-in'])(
    'tightens %s from mid height down, as the form does',
    async (choice) => {
      const page = await stepOf(choice)
      expect(page.get('[data-test=welcome-card] > div:last-child').classes()).toContain('mid:gap-3.5')
    },
  )

  // One row, wrapping only when it must, so the switch adds one line to the card, not two.
  it('puts Back and the other way on one row', async () => {
    const page = await stepOf('choose-sign-in')
    const row = page.get('[data-test=way-switch]')
    expect(row.classes()).toEqual(expect.arrayContaining(['flex', 'flex-wrap']))
    expect(row.find('[data-test=way-back]').exists()).toBe(true)
    expect(row.find('[data-test=to-sign-up]').exists()).toBe(true)
  })
})
