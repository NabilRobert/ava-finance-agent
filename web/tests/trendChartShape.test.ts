// TrendChart draws one set of bars, in the phone's compact shape on a phone-width screen and
// the full shape on a wider one, and changes shape when a window is resized across the line.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import PeriodBars from '@/components/charts/PeriodBars.vue'
import TrendChart from '@/components/charts/TrendChart.vue'

type Listener = (event: { matches: boolean }) => void

// A screen whose width can change: matchMedia answers for it and tells its listeners.
function screenThatResizes(isPhone: boolean): { resize: (toPhone: boolean) => void } {
  const listeners: Listener[] = []
  vi.stubGlobal('matchMedia', () => ({
    matches: isPhone,
    addEventListener: (_type: string, listener: Listener) => listeners.push(listener),
    removeEventListener: () => undefined,
  }))
  return { resize: (toPhone) => listeners.forEach((listener) => listener({ matches: toPhone })) }
}

function chart() {
  return mount(TrendChart, { props: { periods: ['2026-11', '2026-12'], series: [] } })
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('TrendChart on phone and desktop screens', () => {
  it('draws one compact set of bars on a phone', () => {
    screenThatResizes(true)
    const bars = chart().findAllComponents(PeriodBars)
    expect(bars).toHaveLength(1)
    expect(bars[0]!.props('compact')).toBe(true)
  })

  it('turns the bars full size when the window widens past a phone', async () => {
    const screen = screenThatResizes(true)
    const shown = chart()
    screen.resize(false)
    await shown.vm.$nextTick()
    expect(shown.getComponent(PeriodBars).props('compact')).toBe(false)
  })
})
