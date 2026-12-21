// Home's add-email card (D82): shown only while email sign-in is on, for an account with no
// email, until this browser says "Later"; nothing is fetched while email is off.
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AddEmailCard from '@/components/home/AddEmailCard.vue'
import * as email from '@/lib/emailSignin'

vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  signInWays: vi.fn(),
}))

const NO_EMAIL = {
  email: null,
  has_password: false,
  password_min_length: 10,
  has_telegram: true,
  username: 'rinawu',
  email_notice_version: 1,
  can_remove_email: true,
}

beforeEach(() => {
  vi.clearAllMocks()
  window.localStorage.clear()
  vi.mocked(email.signInWays).mockResolvedValue(NO_EMAIL)
})

async function openCard(isEmailOn = true) {
  const card = mount(AddEmailCard, { props: { isEmailOn }, global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return card
}

describe("Home's add-email card", () => {
  it('asks an account with no email to add one, from Account', async () => {
    const card = await openCard()
    expect(card.find('[data-test=add-email-card]').exists()).toBe(true)
    expect(card.getComponent(RouterLinkStub).props('to')).toBe('/account')
  })

  it('stays away, and fetches nothing, while email sign-in is off', async () => {
    const card = await openCard(false)
    expect(card.find('[data-test=add-email-card]').exists()).toBe(false)
    expect(email.signInWays).not.toHaveBeenCalled()
  })

  it('stays away from an account that has an email', async () => {
    vi.mocked(email.signInWays).mockResolvedValue({ ...NO_EMAIL, email: 'rina@example.com' })
    const card = await openCard()
    expect(card.find('[data-test=add-email-card]').exists()).toBe(false)
  })

  it('goes, and stays gone in this browser, after "Later"', async () => {
    const card = await openCard()
    await card.get('button').trigger('click')
    expect(card.find('[data-test=add-email-card]').exists()).toBe(false)
    const again = await openCard()
    expect(again.find('[data-test=add-email-card]').exists()).toBe(false)
    expect(email.signInWays).toHaveBeenCalledTimes(1)
  })
})
