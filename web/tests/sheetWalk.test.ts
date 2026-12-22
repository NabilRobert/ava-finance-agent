// The Google Sheet's connect walkthrough (A6a; boards SheetWalkIntro, SheetWalk1–4,
// SheetWalkChecking, SheetWalkRefused): one step at a time from the intro, the code made when
// step 3 shows, the link checked with the browser's theme, and a refusal taking the person
// back to the step that fixes it. What Yosan checks is tested against Yosan
// (tests/ava/sheet/test_sheet_api.py).
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as api from '@/lib/api'
import { sheetState, type SheetProblem } from '@/lib/sheet'
import { REFUSAL_STEP, boldParts } from '@/lib/sheetWalk'
import SheetWalkthrough from '@/components/sheet/SheetWalkthrough.vue'

const ADDRESS = 'yosan-sheets@example.iam.gserviceaccount.com'
const LINK = 'https://docs.google.com/spreadsheets/d/1aB3xQ9kLm7Tz2Vw/edit'
const IN_HALF_AN_HOUR = () => new Date(Date.now() + 30 * 60 * 1000).toISOString()
const CODE = { code: '7KQ4MX', expires_at: '' }

type Answers = Record<string, unknown>

// Yosan's answers to the walkthrough's posts, by address; a check answers in turn.
function answering(checks: unknown[] = [], getAnswer: unknown = null) {
  const queue = [...checks]
  if (getAnswer) vi.spyOn(api, 'getJson').mockResolvedValue(getAnswer)
  return vi.spyOn(api, 'postJson').mockImplementation(async (path: string) => {
    const answers: Answers = { '/api/sheet/code': { ...CODE, expires_at: IN_HALF_AN_HOUR() } }
    if (path === '/api/sheet/check') return queue.shift()
    return answers[path]
  })
}

async function walkTo(step: number) {
  const walk = mount(SheetWalkthrough, { props: { address: ADDRESS } })
  await walk.get('[data-test=walk-start]').trigger('click')
  for (let at = 1; at < step; at++) {
    await walk.get('[data-test=walk-forward]').trigger('click')
    await flushPromises() // step 3's code arrives before Sudah, lanjut works again
  }
  return walk
}

async function checkLinkOn(walk: Awaited<ReturnType<typeof walkTo>>) {
  await walk.get('[data-test=sheet-link]').setValue(LINK)
  await walk.get('[data-test=walk-forward]').trigger('click')
  await flushPromises()
}

const progress = (walk: Awaited<ReturnType<typeof walkTo>>) => walk.get('[data-test=walk-progress]').text()

afterEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
  Object.assign(sheetState, { state: null, isUnavailable: false, hasFailed: false, code: null, isReplacing: false })
})

describe('the connect walkthrough', () => {
  it('starts with what it takes, then step 1 opens a new sheet in a new tab', async () => {
    answering()
    const walk = mount(SheetWalkthrough, { props: { address: ADDRESS } })
    const intro = walk.text()
    await walk.get('[data-test=walk-start]').trigger('click')
    const opener = walk.get('[data-test=open-new-sheet]')
    expect(intro).toContain('It takes about 3 minutes and a Google account.')
    expect(progress(walk)).toBe('Step 1 of 4')
    expect([opener.attributes('href'), opener.attributes('target')]).toEqual(['https://sheets.new', '_blank'])
    expect(walk.find('[data-test=walk-back]').exists()).toBe(false)
  })

  it("shows Google's button names in bold, and Yosan's address to copy on step 2", async () => {
    answering()
    const walk = await walkTo(2)
    expect(walk.findAll('b').map((bold) => bold.text())).toContain('Share')
    expect(walk.get('[data-test=sheet-address]').text()).toBe(ADDRESS)
  })

  it('makes the code only when step 3 shows, with the minutes it lasts', async () => {
    const post = answering()
    const walk = await walkTo(2)
    const beforeStep3 = post.mock.calls.length
    await walk.get('[data-test=walk-forward]').trigger('click')
    await flushPromises()
    expect(beforeStep3).toBe(0)
    expect(post).toHaveBeenCalledWith('/api/sheet/code')
    expect(walk.get('[data-test=sheet-code]').text()).toBe('7KQ4MX')
    expect(walk.text()).toContain('lasts 30 more minutes')
  })

  it("checks the pasted link with the browser's theme, and says it is connected", async () => {
    window.localStorage.setItem('ava-style-picked', 'dun')
    const post = answering([{ status: 'connected' }], { assets_on: true, is_on: true, connection: null })
    const walk = await walkTo(4)
    const isEmptyDisabled = walk.get('[data-test=walk-forward]').attributes('disabled') !== undefined
    await checkLinkOn(walk)
    expect(isEmptyDisabled).toBe(true)
    expect(post).toHaveBeenCalledWith('/api/sheet/check', { link: LINK, theme: 'dun' })
    expect(walk.emitted('connected')).toHaveLength(1)
  })

  it('goes back to step 2 when the sheet is not shared, and checks the same link again once fixed', async () => {
    const post = answering([{ status: 'problem', problem: 'cant_open' }, { status: 'connected' }], {})
    const walk = await walkTo(4)
    await checkLinkOn(walk)
    const refused = [progress(walk), walk.get('[data-test=walk-refusal]').text()]
    await walk.get('[data-test=walk-forward]').trigger('click')
    await flushPromises()
    expect(refused[0]).toBe('Step 2 of 4')
    expect(refused[1]).toContain("Yosan can't open that sheet yet.")
    expect(post.mock.calls.filter(([path]) => path === '/api/sheet/check')).toHaveLength(2)
    expect(walk.emitted('connected')).toHaveLength(1)
  })

  it('starts again from step 1 when the sheet is not empty', async () => {
    answering([{ status: 'problem', problem: 'not_empty' }])
    const walk = await walkTo(4)
    await checkLinkOn(walk)
    expect(progress(walk)).toBe('Step 1 of 4')
    expect(walk.get('[data-test=walk-forward]').text()).toBe('Done, next')
  })

  it('shows the new code on step 3 when the old one expired', async () => {
    answering([{ status: 'problem', problem: 'code_expired', code: 'NEW234', expires_at: IN_HALF_AN_HOUR() }])
    const walk = await walkTo(4)
    await checkLinkOn(walk)
    expect(progress(walk)).toBe('Step 3 of 4')
    expect(walk.get('[data-test=sheet-code]').text()).toBe('NEW234')
  })

  it('makes a fresh code after a wrong one, since Telegram may have made a newer code', async () => {
    const codes = ['7KQ4MX', 'NEW234']
    vi.spyOn(api, 'postJson').mockImplementation(async (path: string) => {
      if (path === '/api/sheet/code') return { code: codes.shift(), expires_at: IN_HALF_AN_HOUR() }
      return { status: 'problem', problem: 'wrong_code' }
    })
    const walk = await walkTo(4)
    await checkLinkOn(walk)
    expect(progress(walk)).toBe('Step 3 of 4')
    expect(walk.get('[data-test=sheet-code]').text()).toBe('NEW234')
  })

  it('Back clears the refusal and goes one step back', async () => {
    answering([{ status: 'problem', problem: 'wrong_code' }])
    const walk = await walkTo(4)
    await checkLinkOn(walk)
    await walk.get('[data-test=walk-back]').trigger('click')
    expect(progress(walk)).toBe('Step 2 of 4')
    expect(walk.find('[data-test=walk-refusal]').exists()).toBe(false)
  })
})

describe("the walkthrough's script", () => {
  it('sends every refusal to the step that fixes it', () => {
    const fixedAt = (problem: SheetProblem) => REFUSAL_STEP[problem]
    expect([fixedAt('viewer_only'), fixedAt('wrong_code'), fixedAt('not_empty'), fixedAt('google_busy')]).toEqual([
      2, 3, 1, 4,
    ])
  })

  it("bolds what's between double asterisks", () => {
    expect(boldParts('Tap **Share**, then **Copy link**.')).toEqual([
      { text: 'Tap ', isBold: false },
      { text: 'Share', isBold: true },
      { text: ', then ', isBold: false },
      { text: 'Copy link', isBold: true },
      { text: '.', isBold: false },
    ])
  })
})
