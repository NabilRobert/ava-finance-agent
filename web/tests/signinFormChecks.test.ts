// Each email sign-in form checks its input before sending (D93): a refused field says why,
// and the API is never called. The code page's code needs no case of its own: its boxes
// take only digits, and the button stays off until every box is filled.
import { flushPromises, mount, RouterLinkStub, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Component } from 'vue'
import EmailChange from '@/components/account/EmailChange.vue'
import PasswordForm from '@/components/account/PasswordForm.vue'
import EmailCode from '@/components/signin/EmailCode.vue'
import EmailStart from '@/components/signin/EmailStart.vue'
import * as email from '@/lib/emailSignin'
import { MAX_PASSWORD_LENGTH } from '@/lib/signinSchemas'

vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  askEmailCode: vi.fn(),
  loginWithPassword: vi.fn(),
  resetPassword: vi.fn(),
  askAddEmailCode: vi.fn(),
  savePassword: vi.fn(),
}))

const NOT_AN_ADDRESS = 'rina.example.com'
const BAD_EMAIL_WORDS = "This email address can't be used. Check it again."
const TOO_LONG = 'x'.repeat(MAX_PASSWORD_LENGTH + 1)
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

async function open(form: Component, props: Record<string, unknown>): Promise<VueWrapper> {
  const page = mount(form, { props, global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return page
}

async function submit(page: VueWrapper): Promise<void> {
  await page.get('form').trigger('submit')
  await flushPromises()
}

function buttonNamed(page: VueWrapper, text: string) {
  const button = page.findAll('button').find((candidate) => candidate.text() === text)
  if (!button) throw new Error(`no button "${text}"`)
  return button
}

describe('the sign-in email form', () => {
  it('sends no code for something that is not an address', async () => {
    const page = await open(EmailStart, { siteKey: 'site-key' })
    await page.get('input[type=email]').setValue(NOT_AN_ADDRESS)
    await submit(page)
    expect(email.askEmailCode).not.toHaveBeenCalled()
    expect(page.text()).toContain(BAD_EMAIL_WORDS)
  })

  it('sends no forgot-password code for something that is not an address', async () => {
    const page = await open(EmailStart, { siteKey: 'site-key' })
    await page.get('input[type=email]').setValue(NOT_AN_ADDRESS)
    await buttonNamed(page, 'Use a password').trigger('click')
    await page.get('[data-test=forgot-password]').trigger('click')
    await flushPromises()
    expect(email.askEmailCode).not.toHaveBeenCalled()
    expect(page.text()).toContain(BAD_EMAIL_WORDS)
  })

  it("signs in with no password over the server's cap", async () => {
    const page = await open(EmailStart, { siteKey: 'site-key' })
    await page.get('input[type=email]').setValue('rina@example.com')
    await buttonNamed(page, 'Use a password').trigger('click')
    await page.get('input[type=password]').setValue(TOO_LONG)
    await submit(page)
    expect(email.loginWithPassword).not.toHaveBeenCalled()
    expect(page.text()).toContain('A password can have at most 200 characters.')
  })
})

describe("the code page's new password", () => {
  it('resets nothing with a password under the minimum', async () => {
    const page = await open(EmailCode, { email: 'rina@example.com', sent: SENT, siteKey: 'site-key', isReset: true })
    const boxes = page.findAll('[role=group] input')
    for (const [index, digit] of [...'123456'].entries()) await boxes[index]?.setValue(digit)
    await page.get('[data-test=reset-password] input').setValue('short')
    await submit(page)
    expect(email.resetPassword).not.toHaveBeenCalled()
    expect(page.text()).toContain('A password needs at least 10 characters.')
  })
})

describe("Account's forms", () => {
  it('sends no add-email code for something that is not an address', async () => {
    const page = await open(EmailChange, { siteKey: 'site-key', noticeVersion: 1 })
    await page.get('input[type=email]').setValue(NOT_AN_ADDRESS)
    await submit(page)
    expect(email.askAddEmailCode).not.toHaveBeenCalled()
    expect(page.text()).toContain(BAD_EMAIL_WORDS)
  })

  it("saves no password over the server's cap", async () => {
    const page = await open(PasswordForm, { minLength: 10 })
    await page.get('input[type=password]').setValue(TOO_LONG)
    await submit(page)
    expect(email.savePassword).not.toHaveBeenCalled()
    expect(page.text()).toContain('A password can have at most 200 characters.')
  })
})
