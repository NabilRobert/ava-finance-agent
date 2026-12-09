// A chart's key (ChartLegend): what each colour or line stands for, and which ones the person
// has hidden by tapping them. Shared by every chart with more than one thing drawn, so a key
// looks and behaves the same everywhere: bars get a box, a dashed line a dash, a dotted one dots.
import { ref } from 'vue'
import type { ChartShape } from '@/components/charts/ChartShapeSwitch.vue'
import { toggled } from './categories'

export type LegendMark = 'box' | 'dash' | 'dots'

export interface LegendItem {
  key: string
  label: string
  color: string
  mark: LegendMark
  isHidden: boolean
}

// A business's two series, as Home's last fourteen days and Wawasan's weekdays draw them
// (the design's business home): turnover in teal against costs in blush.
export const BUSINESS_SERIES = [
  { key: 'turnover', color: 'var(--color-teal)', labelKey: 'home.business.turnover', direction: 'income' },
  { key: 'costs', color: 'var(--color-blush)', labelKey: 'home.business.costs', direction: 'spending' },
] as const

// As PeriodBars draws them: bars are boxes; as lines, the first series is dashed and the
// others dotted.
export function legendMark(shape: ChartShape, index: number): LegendMark {
  if (shape === 'bars') return 'box'
  return index === 0 ? 'dash' : 'dots'
}

// The keys a chart's legend has hidden, and the switch for one of them.
export function useHiddenKeys() {
  const hidden = ref(new Set<string>())

  function toggle(key: string): void {
    hidden.value = toggled(hidden.value, key)
  }

  function showAll(): void {
    hidden.value = new Set()
  }

  return { hidden, toggle, showAll }
}
