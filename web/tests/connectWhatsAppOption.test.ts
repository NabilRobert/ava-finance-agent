// WhatsApp as a web sign-up's first chat (D87): the option under Connect Telegram. It is
// there only while Yosan has a WhatsApp number, shows the code card once a code is made,
// says when to start waiting for the chat's "YA", and goes back to the button when the
// code runs out.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import ConnectWhatsAppOption from '@/components/signin/ConnectWhatsAppOption.vue'
import * as api from '@/lib/api'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const CODE_MINUTES = 5
const MS_PER_MINUTE = 60_000
let isOn = true

function code(): object {
  return {
    code: '482913',
    message: 'HUBUNGKAN 482913',
    link: 'https://wa.me/628000000001?text=HUBUNGKAN%20482913',
    number: '628000000001',
    minutes: CODE_MINUTES,
    expires_at: new Date(Date.now() + CODE_MINUTES * MS_PER_MINUTE).toISOString(),
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers()
  isOn = true
  vi.stubGlobal('matchMedia', () => ({ matches: true })) // a phone: no QR code to draw
  vi.mocked(api.getJson).mockImplementation(async () => ({ is_on: isOn, connected_at: null }))
  vi.mocked(api.postJson).mockImplementation(async () => code())
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

async function mounted(): Promise<VueWrapper> {
  const option = mount(ConnectWhatsAppOption)
  await flushPromises()
  return option
}

async function connect(option: VueWrapper): Promise<void> {
  await option.get('[data-test=whatsapp-connect]').trigger('click')
  await flushPromises()
}

it('is hidden while Yosan has no WhatsApp number', async () => {
  isOn = false
  expect((await mounted()).find('[data-test=connect-whatsapp]').exists()).toBe(false)
})

it('shows the code card and says to start waiting once a code is made', async () => {
  const option = await mounted()
  await connect(option)
  expect(api.postJson).toHaveBeenCalledWith('/api/whatsapp/code')
  expect(option.get('[data-test=whatsapp-link]').attributes('href')).toContain('wa.me')
  expect(option.emitted('started')).toHaveLength(1)
})

it('goes back to the button when the code runs out', async () => {
  const option = await mounted()
  await connect(option)
  vi.advanceTimersByTime(CODE_MINUTES * MS_PER_MINUTE)
  await flushPromises()
  expect(option.find('[data-test=whatsapp-code]').exists()).toBe(false)
  expect(option.find('[data-test=whatsapp-connect]').exists()).toBe(true)
})

it('says what went wrong when no code could be made, and starts no wait', async () => {
  vi.mocked(api.postJson).mockRejectedValue(new Error('refused'))
  const option = await mounted()
  await connect(option)
  expect(option.find('[role=alert]').exists()).toBe(true)
  expect(option.emitted('started')).toBeUndefined()
})
