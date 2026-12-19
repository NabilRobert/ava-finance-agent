import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, getJson, login, loginWithLink, postJson, readJsonLines, setCsrfToken } from '@/lib/api'

function answering(status: number, body: unknown): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(async () => new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function headersOf(fetchMock: ReturnType<typeof vi.fn>): Record<string, string> {
  const init = fetchMock.mock.calls[0]?.[1] as RequestInit
  return init.headers as Record<string, string>
}

function streamOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
}

afterEach(() => vi.unstubAllGlobals())

describe('the api client', () => {
  it('sends the CSRF token with every change', async () => {
    const fetchMock = answering(200, {})
    setCsrfToken('token-1')
    await postJson('/api/entries/drafts', { text: 'kopi 35rb' })
    expect(headersOf(fetchMock)['X-CSRF-Token']).toBe('token-1')
  })

  it('sends no CSRF token when only reading', async () => {
    const fetchMock = answering(200, { entries: [] })
    setCsrfToken('token-1')
    await getJson('/api/entries', { business_id: null, direction: '' })
    expect(headersOf(fetchMock)['X-CSRF-Token']).toBeUndefined()
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/entries') // empty filters are left out
  })

  it("turns a refusal into an ApiError with Yosan's reason", async () => {
    const refusal = { status: 'refused', reason: 'awaiting_approval' }
    answering(403, refusal)
    await expect(getJson('/api/entries')).rejects.toEqual(new ApiError(403, 'awaiting_approval', refusal))
  })

  // FastAPI's own validation answer is {"detail": [{type, loc, msg}, ...]}, not a reason.
  it('keeps the reason a word when the detail is a list of field problems', async () => {
    const problems = [{ type: 'string_too_long', loc: ['body', 'name'], msg: 'String should have at most 200' }]
    answering(422, { detail: problems })
    const error = (await getJson('/api/assets/holdings').catch((caught: unknown) => caught)) as ApiError
    expect(error.reason).toBe('invalid_request')
  })

  it('signs in with the header that proves the request came from this page', async () => {
    const fetchMock = answering(200, { status: 'pending', csrf_token: 'x' })
    await login({ id: 1, first_name: 'A', auth_date: 1, hash: 'h' })
    expect(headersOf(fetchMock)['X-Requested-With']).toBe('ava')
  })

  it("sends a bot link's token with the chat's code, at its own address, from this page", async () => {
    const fetchMock = answering(200, { status: 'approved', csrf_token: 'x' })
    await loginWithLink('token-from-the-link', '482931')
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/login/link')
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({
      token: 'token-from-the-link',
      code: '482931',
    })
    expect(headersOf(fetchMock)['X-Requested-With']).toBe('ava')
  })
})

describe('reading a streamed answer', () => {
  it('yields each line, even when a line is split across chunks', async () => {
    const events = []
    for await (const event of readJsonLines(streamOf(['{"text":"Hel', 'lo"}\n{"type":"do', 'ne"}\n']))) {
      events.push(event)
    }
    expect(events).toEqual([{ text: 'Hello' }, { type: 'done' }])
  })

  it('keeps a last line that has no newline', async () => {
    const events = []
    for await (const event of readJsonLines(streamOf(['{"type":"done"}']))) events.push(event)
    expect(events).toEqual([{ type: 'done' }])
  })
})
