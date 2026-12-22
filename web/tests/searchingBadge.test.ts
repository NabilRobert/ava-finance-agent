// The searching badge sits in the middle of the part of the results on screen, not of the
// whole list, so a long list doesn't put it below the fold.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'
import SearchingBadge from '@/components/ui/SearchingBadge.vue'

async function resultsAt(top: number, bottom: number) {
  const Results = defineComponent(() => () => h('div', [h(SearchingBadge, { state: 'searching' })]))
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ top, bottom } as DOMRect)
  vi.stubGlobal('innerHeight', 800)
  const shown = mount(Results, { attachTo: document.body })
  await nextTick()
  return shown
}

describe('where the searching badge sits', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('is in the middle of the results on screen when they run past the bottom', async () => {
    const shown = await resultsAt(300, 2000) // on screen from 300 to 800: the middle is 550
    expect(shown.get('[data-test=search-badge-searching]').attributes('style')).toContain('top: 250px')
  })

  it('is in the middle of what is left on screen after scrolling down', async () => {
    const shown = await resultsAt(-500, 2000) // on screen from 0 to 800: 400, which is 900 into them
    expect(shown.get('[data-test=search-badge-searching]').attributes('style')).toContain('top: 900px')
  })
})
