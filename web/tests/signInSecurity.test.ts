// Account's "Masuk & keamanan" card (board Account; D73, D74, D82, D84): the email and
// password rows only while email sign-in is on, adding an email with its code, a password
// checked for length here first, the only chat that can't be disconnected, and signing
// out on every device.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import SignInSecurity from '@/components/account/SignInSecurity.vue'
import * as api from '@/lib/api'
import { ApiError } from '@/lib/api'
import * as email from '@/lib/emailSignin'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  postJson: vi.fn(),
  setCsrfToken: vi.fn(),
}))
vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  signInWays: vi.fn(),
  askEmailCode: vi.fn(),
  saveEmail: vi.fn(),
  savePassword: vi.fn(),
}))

const TELEGRAM_ONLY = {
  email: null,
  has_password: false,
  password_min_length: 10,
  has_telegram: true,
  username: 'rinawu',
}
const WITH_EMAIL = { ...TELEGRAM_ONLY, email: 'rina@example.com' }
const SENT = { status: 'sent', minutes: 5, code_digits: 6 }

beforeEach(() => {
  vi.clearAllMocks()
  window.turnstile = {
    render: (_element, options) => (options.callback('token'), 'widget'),
    reset: () => undefined,
    remove: () => undefined,
  }
})
afterEach(() => {
  delete window.turnstile
})

async function openCard(ways: email.SignInWays, siteKey: string | null = 'site-key'): Promise<VueWrapper> {
  vi.mocked(email.signInWays).mockResolvedValue(ways)
  const card = mount(SignInSecurity, { props: { siteKey } })
  await flushPromises()
  return card
}

function buttonNamed(card: VueWrapper, text: string) {
  const button = card.findAll('button').find((candidate) => candidate.text() === text)
  if (!button) throw new Error(`no button "${text}"`)
  return button
}

async function addEmail(card: VueWrapper): Promise<void> {
  await buttonNamed(card, 'Add email').trigger('click')
  await card.get('input[type=email]').setValue('rina@example.com')
  await card.get('[data-test=email-change] form').trigger('submit')
  await flushPromises()
  const boxes = card.findAll('[role=group] input')
  for (const [index, digit] of [...'482931'].entries()) await boxes[index]?.setValue(digit)
  await flushPromises()
}

describe('the sign-in and security card', () => {
  it('shows only Telegram and signing out while email sign-in is off', async () => {
    const card = await openCard(TELEGRAM_ONLY, null)
    expect(card.find('[data-test=email-row]').exists()).toBe(false)
    expect(card.find('[data-test=password-row]').exists()).toBe(false)
    expect(card.get('[data-test=telegram-row]').text()).toContain('Connected · @rinawu')
    expect(card.get('[data-test=telegram-row]').text()).toContain(
      "Your only connected chat, so it can't be disconnected.",
    )
  })

  it('asks for an email before a password can be set', async () => {
    const card = await openCard(TELEGRAM_ONLY)
    expect(card.get('[data-test=email-row]').text()).toContain('No email yet')
    expect(card.get('[data-test=password-row]').text()).toContain('Add an email first')
    expect(card.get('[data-test=password-row]').find('button').exists()).toBe(false)
  })

  it('adds an email once its code is typed', async () => {
    vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
    vi.mocked(email.saveEmail).mockResolvedValue({})
    const card = await openCard(TELEGRAM_ONLY)
    await addEmail(card)
    expect(email.saveEmail).toHaveBeenCalledWith('rina@example.com', '482931', 'en')
    expect(card.get('[data-test=email-row]').text()).toContain('rina@example.com')
    expect(card.text()).toContain('Email saved.')
  })

  it('goes back to the address when another account has it', async () => {
    vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
    vi.mocked(email.saveEmail).mockRejectedValue(new ApiError(409, 'taken'))
    const card = await openCard(TELEGRAM_ONLY)
    await addEmail(card)
    expect(card.find('[data-test=email-code]').exists()).toBe(false)
    expect(card.text()).toContain('This email belongs to another account.')
  })

  it('stays on the code after a wrong one with tries left', async () => {
    vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
    vi.mocked(email.saveEmail).mockRejectedValue(new ApiError(401, 'wrong', { tries_left: 4 }))
    const card = await openCard(TELEGRAM_ONLY)
    await addEmail(card)
    expect(card.find('[data-test=email-code]').exists()).toBe(true)
    expect(card.text()).toContain('Wrong code. 4 tries left.')
  })

  it('goes back to the address after the last wrong try', async () => {
    vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
    vi.mocked(email.saveEmail).mockRejectedValue(new ApiError(401, 'wrong', { tries_left: 0 }))
    const card = await openCard(TELEGRAM_ONLY)
    await addEmail(card)
    expect(card.find('[data-test=email-code]').exists()).toBe(false)
  })

  it("refuses a short password here, with the server's minimum", async () => {
    const card = await openCard(WITH_EMAIL)
    await buttonNamed(card, 'Set a password').trigger('click')
    await card.get('input[type=password]').setValue('kopi')
    await card.get('[data-test=password-form]').trigger('submit')
    expect(card.text()).toContain('A password needs at least 10 characters.')
    expect(email.savePassword).not.toHaveBeenCalled()
  })

  it("saves a password and keeps this browser's fresh session", async () => {
    vi.mocked(email.savePassword).mockResolvedValue({ csrf_token: 'fresh' })
    const card = await openCard(WITH_EMAIL)
    await buttonNamed(card, 'Set a password').trigger('click')
    await card.get('input[type=password]').setValue('kopi susu tiap pagi')
    await card.get('[data-test=password-form]').trigger('submit')
    await flushPromises()
    expect(api.setCsrfToken).toHaveBeenCalledWith('fresh')
    expect(card.get('[data-test=password-row]').text()).toContain('Set')
    expect(card.text()).toContain('Password saved.')
  })

  it('signs out on every device after asking', async () => {
    vi.mocked(api.postJson).mockResolvedValue({})
    const card = await openCard(WITH_EMAIL)
    await card.get('[data-test=sign-out-all]').trigger('click')
    expect(api.postJson).not.toHaveBeenCalled()
    await buttonNamed(card, 'Sign out everywhere').trigger('click')
    await flushPromises()
    expect(api.postJson).toHaveBeenCalledWith('/api/sessions/end')
    expect(card.emitted('signed-out')).toHaveLength(1)
  })
})
