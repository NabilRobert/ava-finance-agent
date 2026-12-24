// A tab opened before the admin's Freeze (D102, bug 106): /api/me loaded once, so Ask is
// still open there. The refusal Ask then gets is told in words, and it loads /api/me again
// so the banner and the closed pages catch up. Also, the Freeze reason counts characters
// as Ava does, not UTF-16 units.
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import ChatTurn from '@/components/ask/ChatTurn.vue'
import ConfirmBox from '@/components/ui/ConfirmBox.vue'
import { i18n } from '@/i18n'
import * as api from '@/lib/api'
import { type ChatTurn as ChatTurnData, useChat } from '@/lib/chat'
import { newTurn } from '@/lib/chatThread'
import { failureMessage } from '@/lib/failure'
import { catchUpOnFreeze, session } from '@/lib/session'
import type { AnswerEvent, Me } from '@/lib/types'

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  ask: vi.fn(),
  getJson: vi.fn(),
  postJson: vi.fn(),
}))

const STILL_OPEN = { signed_in: true, status: 'approved', is_frozen: false } as Me
const NOW_FROZEN = { ...STILL_OPEN, is_frozen: true } as Me

beforeEach(() => {
  vi.clearAllMocks()
  session.me = STILL_OPEN
  vi.mocked(api.getJson).mockResolvedValue(NOW_FROZEN)
})

it('tells a frozen refusal on Ask in the banner’s words, not its code', () => {
  const turn: ChatTurnData = { ...newTurn(1, 'kopi bulan ini?', []), refusal: 'frozen' }
  const text = mount(ChatTurn, { props: { turn, businessId: null } }).text()
  expect(text).toContain(i18n.global.t('shell.frozen'))
  expect(text).not.toContain('frozen')
})

it('loads who is signed in again after a frozen refusal, so the tab catches up', async () => {
  catchUpOnFreeze('frozen')
  await flushPromises()
  expect(api.getJson).toHaveBeenCalledWith('/api/me')
  expect(session.me?.is_frozen).toBe(true)
})

async function* refusedAsFrozen(): AsyncGenerator<AnswerEvent> {
  yield { status: 'refused', reason: 'frozen' }
}

it('loads it again when a question on Ask comes back refused as frozen', async () => {
  vi.mocked(api.postJson).mockResolvedValue({ status: 'not_an_entry' })
  vi.mocked(api.ask).mockResolvedValue(refusedAsFrozen())
  await useChat(() => null).send('kopi bulan ini berapa?', [])
  await flushPromises()
  expect(api.getJson).toHaveBeenCalledWith('/api/me')
})

it('loads it again from any refused call told through failureMessage', async () => {
  failureMessage(new api.ApiError(403, 'frozen'))
  await flushPromises()
  expect(api.getJson).toHaveBeenCalledWith('/api/me')
})

it('leaves it alone for other refusals and once the tab knows', async () => {
  catchUpOnFreeze('rate_limited')
  session.me = NOW_FROZEN
  catchUpOnFreeze('frozen')
  await flushPromises()
  expect(api.getJson).not.toHaveBeenCalled()
})

it('takes a reason of 200 emoji, as Ava counts characters, and not 201', async () => {
  const box = mount(ConfirmBox, {
    props: { message: 'Freeze?', confirmLabel: 'Freeze', noteLabel: 'Why', noteMax: 200 },
  })
  await box.get('[data-test="note"]').setValue('🙂'.repeat(200))
  expect(box.get('[data-test="confirm"]').attributes('disabled')).toBeUndefined()
  await box.get('[data-test="note"]').setValue('🙂'.repeat(201))
  expect(box.get('[data-test="confirm"]').attributes('disabled')).toBeDefined()
})
