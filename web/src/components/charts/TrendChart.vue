<script setup lang="ts">
// Money per period with a Batang/Garis switch (boards Desktop, DesktopWawasan, Wawasan): the
// same numbers as bars or as a line (PeriodBars shape). The heading and its note go in the
// slots; the switch sits beside the heading. Given names for its series (and the average),
// a legend under the heading says what each colour and line is, and hides one when tapped.
import { computed, ref } from 'vue'
import type { Grain } from '@/lib/dateRange'
import { legendMark, useHiddenKeys, type LegendItem } from '@/lib/legend'
import PeriodBars, { type BarSeries } from '@/components/PeriodBars.vue'
import ChartLegend from './ChartLegend.vue'
import ChartShapeSwitch, { type ChartShape } from './ChartShapeSwitch.vue'

const AVERAGE_KEY = 'average'

const props = defineProps<{
  periods: string[]
  series: BarSeries[]
  grain?: Grain
  accent?: string
  average?: number
  currency?: string
  showValues?: boolean
  tall?: boolean
  compact?: boolean
  valueTone?: 'neg' | 'pos'
  titles?: string[]
  seriesLabels?: string[] // a legend's names, one per series
  averageLabel?: string // the dashed average's name in the legend
}>()
const selected = defineModel<string>('selected')
const shape = ref<ChartShape>('bars')
const { hidden, toggle } = useHiddenKeys()
const seriesKey = (index: number): string => `series-${index}`
const shownSeries = computed(() =>
  props.series.map((s, index) => ({ ...s, isHidden: hidden.value.has(seriesKey(index)) })),
)
// PeriodBars draws the average dashed in the accent colour on a line, quiet among bars.
const averageColor = computed(() => (shape.value === 'line' ? 'var(--color-plum)' : 'var(--muted)'))
const legend = computed<LegendItem[]>(() => {
  const items: LegendItem[] = (props.seriesLabels ?? []).map((label, index) => ({
    key: seriesKey(index),
    label,
    color: props.series[index]?.lineColor ?? props.series[index]?.color ?? '',
    mark: legendMark(shape.value, index),
    isHidden: hidden.value.has(seriesKey(index)),
  }))
  if (props.average && props.averageLabel) {
    const isHidden = hidden.value.has(AVERAGE_KEY)
    items.push({ key: AVERAGE_KEY, label: props.averageLabel, color: averageColor.value, mark: 'dash', isHidden })
  }
  return items
})
</script>

<template>
  <section class="flex flex-col gap-3">
    <div class="flex items-center justify-between gap-3">
      <slot name="title" />
      <ChartShapeSwitch v-model="shape" />
    </div>
    <slot name="note" />
    <ChartLegend v-if="legend.length" class="-mt-1 -ml-2" :items="legend" @toggle="toggle" />
    <PeriodBars
      v-model:selected="selected"
      :periods="periods"
      :series="shownSeries"
      :grain="grain"
      :accent="accent"
      :average="average"
      :is-average-hidden="hidden.has(AVERAGE_KEY)"
      :currency="currency"
      :show-values="showValues"
      :tall="tall"
      :compact="compact"
      :value-tone="valueTone"
      :titles="titles"
      :shape="shape"
    />
    <slot />
  </section>
</template>
