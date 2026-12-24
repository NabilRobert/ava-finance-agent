// The shared no-account piece (the Sign in / Create choice): Sign in proved who someone is but
// found no account, so it offers Create an account with the kept proof, or another way. The
// email code page and the Sign in way's Telegram button each pass their words and sign-up.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import NoAccount from '@/components/signin/NoAccount.vue'
import { switchLang } from '@/i18n'
import { ApiError } from '@/lib/api'
import { emailFailureMessage } from '@/lib/emailSignin'

const TEXT = 'No Yosan account uses this Telegram.'
const OTHER = 'Back'
const signUp = vi.fn<() => Promise<unknown>>()

beforeEach(() => {
  vi.clearAllMocks()
  switchLang('en') // the default language is Indonesian
})

function openNoAccount(): VueWrapper {
  return mount(NoAccount, { props: { text: TEXT, otherLabel: OTHER, signUp } })
}

async function create(page: VueWrapper): Promise<void> {
  await page.get('[data-test=no-account-create]').trigger('click')
  await flushPromises()
}

describe('the no-account piece', () => {
  it('says who was not found in a calm card, not an alert', () => {
    const note = openNoAccount().get('[data-test=no-account]')
    expect(note.text()).toBe(TEXT)
    expect(note.attributes('role')).toBe('status')
  })

  it('names the other way out with the words it is given', async () => {
    const page = openNoAccount()
    expect(page.get('[data-test=no-account-other]').text()).toBe(OTHER)
    await page.get('[data-test=no-account-other]').trigger('click')
    expect(page.emitted('other')).toHaveLength(1)
    expect(signUp).not.toHaveBeenCalled()
  })

  it('creates the account with the sign-up it is given', async () => {
    signUp.mockResolvedValue({ status: 'unregistered', csrf_token: 'csrf' })
    const page = openNoAccount()
    await create(page)
    expect(signUp).toHaveBeenCalledTimes(1)
    expect(page.emitted('signed-in')).toHaveLength(1)
  })

  it('shows it is busy, and creates only once, while the sign-up runs', async () => {
    signUp.mockReturnValue(new Promise(() => undefined))
    const page = openNoAccount()
    await create(page)
    expect(page.get('[data-test=no-account-create]').text()).toBe('Signing in…')
    await create(page)
    expect(signUp).toHaveBeenCalledTimes(1)
  })

  it('goes back a step when the kept proof ran out of time', async () => {
    signUp.mockRejectedValue(new ApiError(410, 'that code is used or expired', {}))
    const page = openNoAccount()
    await create(page)
    expect(page.emitted('gone')).toHaveLength(1)
    expect(page.emitted('signed-in')).toBeUndefined()
  })

  it('stays and says why when the sign-up fails for another reason', async () => {
    const outOfReach = new ApiError(503, 'not ready', {})
    signUp.mockRejectedValue(outOfReach)
    const page = openNoAccount()
    await create(page)
    expect(page.text()).toContain(emailFailureMessage(outOfReach))
    expect(page.emitted('gone')).toBeUndefined()
    expect(page.get('[data-test=no-account-create]').attributes('disabled')).toBeUndefined()
  })
})
