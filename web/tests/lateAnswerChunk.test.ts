// The Ask answer is an async chunk. On a slow CI run it arrived after the test file's page
// was torn down, mounted there, and failed the run with "window is not defined". tests/setup.ts
// unmounts every component when its test ends, so a chunk that comes late is dropped. This
// holds the chunk back, takes the page away as the teardown does, then lets it arrive.
import { mount } from '@vue/test-utils'
import { afterAll, it, vi } from 'vitest'
import { turnFromMessage } from '@/lib/chatThread'
import ChatTurn from '@/components/ask/ChatTurn.vue'

const LATE_CHUNK_WAIT_MS = 20 // long enough for the released chunk to settle and mount

const chunk = vi.hoisted(() => {
  let release = (): void => {}
  const arrived = new Promise<void>((resolve) => (release = resolve))
  return { arrived, release }
})

vi.mock('@/components/ask/AnswerBody.vue', async (original) => {
  await chunk.arrived
  return original()
})

it('mounts a finished answer whose chunk is still loading', () => {
  const turn = turnFromMessage(1, {
    message_id: 'm1',
    kind: 'question',
    channel: 'web',
    created_at: '2026-12-09T02:12:00Z',
    request_id: 'r1',
    draft_id: null,
    outcome: null,
    entry_id: null,
    receipts: [],
    text: 'berapa kopi?',
    answer: 'Rp35.000.',
  })
  mount(ChatTurn, { props: { turn, businessId: null } })
})

afterAll(async () => {
  // A late chunk would throw here, as an unhandled error that fails the run.
  const page = globalThis.window
  // @ts-expect-error -- taking the page away on purpose, as the teardown does
  delete globalThis.window
  chunk.release()
  await new Promise((resolve) => setTimeout(resolve, LATE_CHUNK_WAIT_MS))
  globalThis.window = page
})
