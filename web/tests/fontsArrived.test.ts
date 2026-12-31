// The first sign-in screen's buttons wait for the page's own fonts, since the words above them
// can take another line when those arrive (bug 301): hidden with their room kept, for 3 seconds
// at most, and only once in a visit.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const BUTTONS = '[data-test=sign-in-choice]'
let letFontsIn = (): void => {}

function holdFonts(): void {
  const ready = new Promise<void>((resolve) => (letFontsIn = resolve))
  Object.defineProperty(document, 'fonts', { value: { ready }, configurable: true }) // jsdom has none
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.resetModules() // a new visit: whether the fonts are in is kept for the whole one
  holdFonts()
})

afterEach(() => {
  vi.useRealTimers()
  Reflect.deleteProperty(document, 'fonts')
})

async function firstScreen(): Promise<VueWrapper> {
  const { default: SignInChoice } = await import('@/components/signin/SignInChoice.vue')
  const page = mount(SignInChoice, {
    props: { whatsappGreeting: null },
    global: { stubs: { WelcomeLayout: { template: '<div><slot /></div>' } } },
  })
  await flushPromises()
  return page
}

const areButtonsHidden = (page: VueWrapper): boolean => page.get(BUTTONS).classes('invisible')

describe("the first sign-in screen's buttons", () => {
  it('are hidden, with their room kept, until the fonts are in', async () => {
    const page = await firstScreen()
    expect(page.get('[data-test=what-yosan-is]').isVisible()).toBe(true)
    expect(areButtonsHidden(page)).toBe(true)
    letFontsIn()
    await flushPromises()
    expect(areButtonsHidden(page)).toBe(false)
  })

  it('show after 3 seconds when the fonts never come', async () => {
    const page = await firstScreen()
    await vi.advanceTimersByTimeAsync(2_999)
    expect(areButtonsHidden(page)).toBe(true)
    await vi.advanceTimersByTimeAsync(1)
    expect(areButtonsHidden(page)).toBe(false)
  })

  it('show at once when the screen is opened again', async () => {
    await firstScreen()
    letFontsIn()
    await flushPromises()
    holdFonts() // still loading something else must not hide them a second time
    expect(areButtonsHidden(await firstScreen())).toBe(false)
  })
})
