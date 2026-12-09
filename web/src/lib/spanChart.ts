// Wawasan's chart data: the totals per period over the span, last year's beside them while
// the comparison is "a year ago", and the periods and grain they were loaded for. A new span
// or grain loads quietly: the chart shown stays (the page dims it) until the new one has
// arrived, then the periods, the grain and the totals change at once, so the bars move to
// the new periods (growing in, chart-motion.css) instead of the page emptying and reloading.
import { ref, type Ref } from 'vue'
import { periodsIn, yearEarlier, type DayRange, type Grain } from './dateRange'
import { loadTotals } from './entries'
import type { RangeTotals } from './types'

interface SpanChartInputs {
  range: Ref<DayRange>
  grain: Ref<Grain>
  isYearAgo: () => boolean // compared with a year ago: load last year's bars too
  businessId: () => string | null
}

export function useSpanChart(inputs: SpanChartInputs) {
  const totals = ref<RangeTotals | null>(null)
  const yearAgo = ref<RangeTotals | null>(null)
  const periods = ref<string[]>([])
  const grain = ref<Grain>(inputs.grain.value)
  const isLoading = ref(false)
  let request = 0 // when loads overlap, only the newest one's answer is shown

  function lastYearOf(range: DayRange, at: Grain): Promise<RangeTotals | null> {
    return inputs.isYearAgo() ? loadTotals(inputs.businessId(), yearEarlier(range), at) : Promise.resolve(null)
  }

  async function load(): Promise<void> {
    const asked = ++request
    const range = inputs.range.value
    const at = inputs.grain.value
    isLoading.value = true
    try {
      const [inRange, lastYear] = await Promise.all([loadTotals(inputs.businessId(), range, at), lastYearOf(range, at)])
      if (asked !== request) return
      totals.value = inRange
      yearAgo.value = lastYear
      periods.value = periodsIn(range, at)
      grain.value = at
    } finally {
      if (asked === request) isLoading.value = false
    }
  }

  // The comparison changed: only last year's bars come or go, for the span shown.
  async function loadYearAgo(): Promise<void> {
    yearAgo.value = await lastYearOf(inputs.range.value, grain.value)
  }

  // A new business: nothing of the last one's stays on screen.
  function forget(): void {
    totals.value = null
    yearAgo.value = null
  }

  return { totals, yearAgo, periods, grain, isLoading, load, loadYearAgo, forget }
}
