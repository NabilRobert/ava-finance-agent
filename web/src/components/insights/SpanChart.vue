<script setup lang="ts">
// Wawasan's chart: money per day, month or year over the span (spending, income or both),
// with its total and average, and a bar the person can pick to focus the rest of the page
// on (`selected`, '' for the whole span). Given `yearAgo` (the same span a year earlier),
// each bar gets last year's beside it in grey, and the total its change from last year;
// with Both shown, the chart keeps its two directions and leaves last year out. Beside the
// Batang/Garis switch, Hari/Bulan/Tahun asks the page for another grain (pick-grain): by
// year, the years side by side. With two things drawn (Both, or last year beside this
// span), a legend names each colour; tapping one hides it (lib/legend.ts).
import type { Option } from '@/lib/options'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { average, periodSeries } from '@/lib/chart'
import { GRAINS, periodYearEarlier, type Grain } from '@/lib/dateRange'
import { percentChange } from '@/lib/highlights'
import { legendMark, useHiddenKeys, type LegendItem } from '@/lib/legend'
import { formatCompact } from '@/lib/money'
import type { PeriodTotal } from '@/lib/types'
import PeriodBars, { type BarSeries } from '@/components/PeriodBars.vue'
import ChartLegend from '@/components/charts/ChartLegend.vue'
import ChartShapeSwitch, { type ChartShape } from '@/components/charts/ChartShapeSwitch.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

export type Kind = 'spending' | 'income' | 'both'

const props = defineProps<{
  totals: PeriodTotal[]
  periods: string[]
  grain: Grain
  kind: Kind
  kinds: Option<Kind>[] // the page's Out / In / Both names, for the heading
  currency: string
  todayPeriod: string
  yearAgo?: PeriodTotal[] | null
  grainAsked?: Grain // the grain picked, shown on the switch while its bars load
}>()
const selected = defineModel<string>('selected', { required: true })
const emit = defineEmits<{ 'pick-grain': [grain: Grain] }>()
const grains = computed(() => GRAINS.map((value) => ({ value, label: t(`range.grains.${value}`) })))
const shape = ref<ChartShape>('bars') // the Batang/Garis switch
const { t } = useI18n()

// The design's colours (board DesktopWawasan): teal bars, the picked bar in the accent
// colour (spending) or the income colour; shown together, income is mint.
const series = computed<BarSeries[]>(() => {
  const spending = {
    values: periodSeries(props.totals, props.periods, 'spending', props.currency),
    color: 'var(--color-teal)',
    accent: 'var(--color-plum)',
  }
  const income = {
    values: periodSeries(props.totals, props.periods, 'income', props.currency),
    color: 'var(--color-teal)',
    accent: 'var(--pos)',
  }
  if (props.kind === 'both') return [spending, { ...income, color: 'var(--color-mint)' }]
  return [props.kind === 'income' ? income : spending]
})
// Last year's value for each bar, read at the same period a year earlier.
const lastYear = computed<BarSeries | null>(() => {
  if (!props.yearAgo || props.kind === 'both') return null
  const earlier = props.periods.map((period) => periodYearEarlier(period, props.grain))
  const values = periodSeries(props.yearAgo, earlier, props.kind, props.currency)
  return { values, color: 'var(--other)', accent: 'var(--other)' }
})
// This span's bars stay first, so the value over a picked bar is this year's.
const drawnSeries = computed(() => (lastYear.value ? [...series.value, lastYear.value] : series.value))
// Each drawn series' legend key and name: Out and In for Both, else this span and last year.
const seriesNames = computed<[key: string, label: string][]>(() => {
  if (props.kind === 'both')
    return props.kinds.filter((k) => k.value !== 'both').map((k): [string, string] => [k.value, k.label])
  return [
    ['now', t('highlights.legend.now')],
    ['yearAgo', t('highlights.legend.yearAgo')],
  ]
})
const { hidden, toggle, showAll } = useHiddenKeys()
watch(() => props.kind, showAll) // a new kind draws new series, all shown
const shownSeries = computed(() =>
  drawnSeries.value.map((s, index) => ({ ...s, isHidden: hidden.value.has(seriesNames.value[index]?.[0] ?? '') })),
)
const legend = computed<LegendItem[]>(() => {
  if (drawnSeries.value.length < 2) return []
  return drawnSeries.value.map((s, index) => {
    const [key, label] = seriesNames.value[index] ?? ['', '']
    return {
      key,
      label,
      color: s.lineColor ?? s.color,
      mark: legendMark(shape.value, index),
      isHidden: hidden.value.has(key),
    }
  })
})
const firstValues = computed(() => series.value[0]?.values ?? [])
const sum = (values: number[]): number => values.reduce((total, value) => total + value, 0)
const seriesTotal = computed(() => formatCompact(sum(firstValues.value), props.currency))
const changeFromLastYear = computed(() =>
  lastYear.value ? percentChange(sum(firstValues.value), sum(lastYear.value.values)) : null,
)
const seriesAverage = computed(() => formatCompact(average(firstValues.value), props.currency))
const kindLabel = computed(() => props.kinds.find((k) => k.value === props.kind)?.label ?? '')
const chartTitle = computed(() =>
  props.kind === 'both'
    ? t(`insights.bothTitle.${props.grain}`)
    : t(`insights.perPeriod.${props.grain}`, { kind: kindLabel.value }),
)
</script>

<template>
  <section class="flex flex-col gap-2.5">
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
      <h2 class="m-0 text-xl md:text-[22px]">
        <span class="md:hidden">{{ kind === 'both' ? $t('common.both') : kindLabel }}</span
        ><span class="max-md:hidden">{{ chartTitle }}</span>
      </h2>
      <span class="ml-auto flex items-center gap-2 md:order-last md:ml-3">
        <SegmentedControl
          :model-value="grainAsked ?? grain"
          :options="grains"
          :label="$t('range.grain')"
          dense
          data-test="chart-grain"
          @update:model-value="emit('pick-grain', $event)"
        />
        <ChartShapeSwitch v-model="shape" />
      </span>
      <span class="text-sm text-muted max-md:w-full md:hidden">{{
        $t('home.average', { amount: seriesAverage })
      }}</span>
      <i18n-t
        keypath="insights.total"
        tag="span"
        class="text-[15px] text-muted max-md:hidden md:ml-auto"
        scope="global"
      >
        <template #amount
          ><b class="text-ink">{{ seriesTotal }}</b></template
        >
        <template #avg>{{ seriesAverage }}</template>
      </i18n-t>
    </div>
    <div v-if="legend.length" class="-ml-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
      <ChartLegend :items="legend" @toggle="toggle" />
      <span v-if="changeFromLastYear !== null" data-test="year-change">
        {{ changeFromLastYear >= 0 ? '▲' : '▼' }}
        {{ $t('highlights.totalVsYearAgo', { pct: Math.abs(changeFromLastYear) }) }}
      </span>
    </div>
    <PeriodBars
      v-model:selected="selected"
      class="max-md:hidden"
      :periods="periods"
      :grain="grain"
      :accent="todayPeriod"
      :series="shownSeries"
      :currency="currency"
      :shape="shape"
      show-values
      tall
    />
    <PeriodBars
      v-model:selected="selected"
      class="md:hidden"
      :periods="periods"
      :grain="grain"
      :accent="todayPeriod"
      :series="shownSeries"
      :shape="shape"
      compact
    />
    <button v-if="selected" class="w-fit text-[15px] text-plum-ink" data-test="whole-range" @click="selected = ''">
      {{ $t('insights.wholeRange') }}
    </button>
  </section>
</template>
