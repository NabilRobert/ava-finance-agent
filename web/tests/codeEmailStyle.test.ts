// Yosan's emails take the look of the theme this browser shows: both code requests send it
// (D96), so does accepting the agreement, for a web sign-up's welcome email (D99), and a
// browser that never picked one sends the default theme.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { acceptAgreement } from '@/lib/agreement'
import * as api from '@/lib/api'
import { askAddEmailCode, askEmailCode } from '@/lib/emailSignin'
import { DEFAULT_STYLE } from '@/lib/preferences'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  postJson: vi.fn(),
  signIn: vi.fn(),
}))

const PICKED_KEY = 'ava-style-picked'

afterEach(() => {
  window.localStorage.clear()
  vi.clearAllMocks()
})

describe('the code email theme', () => {
  it('sends the picked theme with a sign-in code request', async () => {
    window.localStorage.setItem(PICKED_KEY, 'ddo')
    await askEmailCode('rina@example.com', 'id', 'token-1')
    expect(api.signIn).toHaveBeenCalledWith('/api/login/email/code', expect.objectContaining({ style: 'ddo' }))
  })

  it('sends the picked theme when adding an email', async () => {
    window.localStorage.setItem(PICKED_KEY, 'dun')
    await askAddEmailCode('rina@example.com', 'en', 'token-1', 1)
    expect(api.postJson).toHaveBeenCalledWith('/api/account/email/code', expect.objectContaining({ style: 'dun' }))
  })

  it('sends the picked theme when accepting the agreement', async () => {
    window.localStorage.setItem(PICKED_KEY, 'mot')
    await acceptAgreement(8)
    expect(api.postJson).toHaveBeenCalledWith('/api/agreement', { version: 8, style: 'mot' })
  })

  it('sends the default theme from a browser that never picked one', async () => {
    await askEmailCode('rina@example.com', 'id', 'token-1')
    expect(api.signIn).toHaveBeenCalledWith('/api/login/email/code', expect.objectContaining({ style: DEFAULT_STYLE }))
  })
})
