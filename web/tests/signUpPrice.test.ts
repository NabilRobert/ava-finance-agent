// The price before anyone signs up (D160): the free month, the price after it and what not
// paying leads to, wherever an account can begin. Every number is Ava's, and while plans are
// off none of it shows.
import { RouterLinkStub, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import NoAccount from '@/components/signin/NoAccount.vue'
import SignInChoice from '@/components/signin/SignInChoice.vue'
import SignInWays from '@/components/signin/SignInWays.vue'
import { session } from '@/lib/session'
import type { Me } from '@/lib/types'
import PublicAboutPage from '@/pages/PublicAboutPage.vue'

const PRICE = '[data-test=sign-up-price]'
// Not today's price or days, so a number typed into a component would show.
const OFFER = { price_minor: 45_000, currency: 'IDR', extra_days: 5, frozen_days: 20 }
const SIGNED_OUT: Me = { signed_in: false, bot_username: 'yosan_demo_bot', bot_id: '1000' }
const WAYS = {
  botId: '1000',
  botUsername: 'yosan_demo_bot',
  isTelegramReady: true,
  startEmail: '',
  problem: '',
  whatsappGreeting: null,
  whatsappSignIn: null,
}
const global = { stubs: { RouterLink: RouterLinkStub, DemoChat: true } }

const firstChoice = () => mount(SignInChoice, { props: { whatsappGreeting: null }, global })
const SCREENS = {
  'Create an account': () => mount(SignInWays, { props: { ...WAYS, isSignUp: true, hasChoice: true }, global }),
  'the no-account screen': () =>
    mount(NoAccount, { props: { text: '', otherLabel: '', signUp: () => Promise.resolve() }, global }),
  'the public About': () => mount(PublicAboutPage, { props: { signedIn: false }, global }),
}

afterEach(() => {
  session.me = null
})

describe('the price before signing up', () => {
  it.each(Object.entries(SCREENS))('is on %s, with Ava’s numbers', (_name, open) => {
    session.me = { ...SIGNED_OUT, offer: OFFER }
    const said = open().get(PRICE).text()
    expect(said).toContain('The first month is free, then Rp45.000 a month. If you don’t pay')
    expect(said).toContain('after 5 extra days')
    expect(said).toContain('20 days later')
  })

  it('is one line on the first choice, which has no room for the rest', () => {
    session.me = { ...SIGNED_OUT, offer: OFFER }
    expect(firstChoice().get(PRICE).text()).toBe('The first month is free, then Rp45.000 a month.')
  })

  it.each(Object.entries({ ...SCREENS, 'the first choice': firstChoice }))(
    'is not on %s while plans are off',
    (_name, open) => {
      session.me = { ...SIGNED_OUT, offer: null }
      expect(open().find(PRICE).exists()).toBe(false)
    },
  )

  it.each([true, false])('is not on Sign in, which has no room for it (after the choice: %s)', (hasChoice) => {
    session.me = { ...SIGNED_OUT, offer: OFFER }
    const signIn = mount(SignInWays, { props: { ...WAYS, isSignUp: false, hasChoice }, global })
    expect(signIn.find(PRICE).exists()).toBe(false)
  })
})

describe('the chip beside the headline', () => {
  it('promises only the first month free once plans have a start day', () => {
    session.me = { ...SIGNED_OUT, offer: OFFER }
    expect(firstChoice().get('[data-test=welcome-chips]').text()).toContain('First month free')
    session.me = { ...SIGNED_OUT, offer: null }
    expect(firstChoice().get('[data-test=welcome-chips]').text()).toContain('Start free')
  })
})
