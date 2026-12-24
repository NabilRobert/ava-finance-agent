// Web sign-up on the sign-in page (D94): with WEB_SIGNUP_ON every address is sent a code,
// so the code page says it was sent instead of "if it is on an account". The rest of the
// sign-up is the agreement and Connect Telegram, which have their own tests.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'
import SignIn from '@/components/signin/SignIn.vue'
import * as email from '@/lib/emailSignin'
import { createAvaRouter } from '@/router'

vi.mock('@/lib/emailSignin', async (original) => ({
  ...(await original<typeof import('@/lib/emailSignin')>()),
  askEmailCode: vi.fn(),
}))

const DEWI = 'dewi@example.com'
const SENT = { status: 'sent', minutes: 5, code_digits: 6 }

beforeEach(() => {
  vi.clearAllMocks()
  // Cloudflare's always-pass test key: the widget hands a token at once.
  window.turnstile = {
    render: (_element, given) => {
      given.callback('token')
      return 'widget'
    },
    reset: () => undefined,
    remove: () => undefined,
  }
})

async function codePage(isSignUpOn: boolean): Promise<VueWrapper> {
  vi.mocked(email.askEmailCode).mockResolvedValue(SENT)
  const router = createAvaRouter(createMemoryHistory())
  await router.push('/')
  const page = mount(SignIn, {
    props: { botId: '42', botUsername: 'ava_bot', emailSiteKey: 'site-key', isSignUpOn },
    global: { plugins: [router] },
  })
  await flushPromises()
  // With sign-up on the page opens on a choice (SignInChoice): this is the Create way.
  if (isSignUpOn) await page.get('[data-test=choose-sign-up]').trigger('click')
  await page.get('input[type=email]').setValue(DEWI)
  await page.get('[data-test=email-start]').trigger('submit')
  await flushPromises()
  return page
}

describe('the code page while web sign-up is on', () => {
  it('says the code was sent, since every address gets one', async () => {
    const page = await codePage(true)
    expect(page.get('[data-test=code-form]').text()).toContain(`We sent a 6-digit code to ${DEWI}.`)
  })
})

describe('the code page while web sign-up is off', () => {
  it('still says the code went only if the address is on an account', async () => {
    const page = await codePage(false)
    expect(page.get('[data-test=code-form]').text()).toContain(`If ${DEWI} is on a Yosan account, we sent it`)
  })
})
