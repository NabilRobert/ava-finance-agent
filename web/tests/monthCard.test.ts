// The Home card's figure: income minus spending by default, or only one side, picked on
// the card's own switch.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MonthCard from '@/components/insights/MonthCard.vue'

const PROPS = { month: 'December' }

function card() {
  return mount(MonthCard, { props: { ...PROPS, spent: 20_880_230, earned: 74_664_380 } })
}

describe('the Home card', () => {
  it('shows income minus spending by default', () => {
    const shown = card()
    expect(shown.get('[data-test=net] .sr-only').text()).toBe('Rp53.784.150')
    expect(shown.get('[data-test=card-net]').attributes('aria-checked')).toBe('true')
    expect(shown.text()).toContain('December · left')
  })

  it('shows only what went out, with its own heading', async () => {
    const shown = card()
    await shown.get('[data-test=card-spending]').trigger('click')
    expect(shown.get('[data-test=net] .sr-only').text()).toBe('Rp20.880.230')
    expect(shown.text()).toContain('December · spent')
  })

  it('shows only what came in', async () => {
    const shown = card()
    await shown.get('[data-test=card-income]').trigger('click')
    expect(shown.get('[data-test=net] .sr-only').text()).toBe('+Rp74.664.380')
    expect(shown.text()).toContain('December · income')
  })
})
