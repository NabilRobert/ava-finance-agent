// The support email (HelpContact): a link that opens the person's own mail, on the sign-in
// screens' foot, Paket and Account; the chats' "lapor" only for someone signed in while
// reports are on; and nothing at all while no address is set.
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import HelpContact from '@/components/ui/HelpContact.vue'
import WelcomeLayout from '@/components/signin/WelcomeLayout.vue'
import { switchLang } from '@/i18n'
import { session } from '@/lib/session'
import type { Me } from '@/lib/types'
import AccountPage from '@/pages/AccountPage.vue'
import { createAvaRouter } from '@/router'
import { planToday, summaryWith, viewWith } from './planFixtures'
import { ME, pageWith } from './planPageMount'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRouter: () => ({ replace: vi.fn() }),
}))

const EMAIL = 'support@example.com'
const HELP = '[data-test=help-contact]'
const SIGNED_OUT: Me = { signed_in: false, bot_username: 'yosan_demo_bot', bot_id: '1000', support_email: EMAIL }
const SIGNED_IN: Me = { ...ME, reports: true, support_email: EMAIL }
const EMAIL_ONLY = `Need help? Email ${EMAIL}`
const WITH_LAPOR = `Need help? Type “report” to Yosan on WhatsApp, /lapor on Telegram, or email ${EMAIL}`

beforeEach(() => vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}'))))
afterEach(() => {
  session.me = null
  switchLang('en') // the other tests read English (setup.ts)
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('HelpContact', () => {
  it('shows the address as a link that opens a mail to it', () => {
    const link = mount(HelpContact, { props: { email: EMAIL } }).get('a')
    expect(link.text()).toBe(EMAIL)
    expect(link.attributes('href')).toBe(`mailto:${EMAIL}`)
  })

  it.each([null, undefined, ''])('shows nothing without an address (%s)', (email) => {
    expect(
      mount(HelpContact, { props: { email, namesLapor: true } })
        .find(HELP)
        .exists(),
    ).toBe(false)
  })

  it('says it in Indonesian, with lapor and without', () => {
    switchLang('id')
    const text = (namesLapor: boolean) => mount(HelpContact, { props: { email: EMAIL, namesLapor } }).text()
    expect(text(false)).toBe(`Butuh bantuan? Email ${EMAIL}`)
    expect(text(true)).toBe(
      `Butuh bantuan? Ketik “lapor” ke Yosan di WhatsApp, /lapor di Telegram, atau email ${EMAIL}`,
    )
  })
})

describe('where the support email shows', () => {
  function welcomeFoot(me: Me) {
    session.me = me
    const router = createAvaRouter(createMemoryHistory())
    return mount(WelcomeLayout, { global: { plugins: [router] } }).get('footer')
  }

  it('is on the foot of the signed-out screens, with the email alone', () => {
    expect(welcomeFoot(SIGNED_OUT).get(HELP).text()).toBe(EMAIL_ONLY)
  })

  it('is not on the steps after signing in (the agreement, the setup)', () => {
    expect(welcomeFoot(SIGNED_IN).find(HELP).exists()).toBe(false)
  })

  it.each([
    [true, WITH_LAPOR],
    [false, EMAIL_ONLY],
  ])('is on Account, naming lapor only while reports are on (%s)', (reports, words) => {
    session.me = { ...SIGNED_IN, reports }
    const router = createAvaRouter(createMemoryHistory())
    expect(
      mount(AccountPage, { global: { plugins: [router] } })
        .get(HELP)
        .text(),
    ).toBe(words)
  })

  it('is on Paket', async () => {
    session.me = SIGNED_IN
    const page = await pageWith(summaryWith(planToday('free_month', '2027-02-03')), viewWith(null))
    expect(page.get(HELP).text()).toBe(WITH_LAPOR)
  })
})
