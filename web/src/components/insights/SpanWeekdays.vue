<script setup lang="ts">
// Money per weekday over the span in focus, Monday first, with the day that has the most.
// A business sees turnover against costs, with the average turnover per day, as its Home
// shows for the last fourteen days, with a legend whose items hide either; a person sees
// what the page's Out / In switch shows.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { weekdayNames } from '@/lib/dateRange'
import { busiestDay, perDay, WEEKDAYS, weekdaySeries } from '@/lib/highlights'
import { BUSINESS_SERIES, useHiddenKeys, type LegendItem } from '@/lib/legend'
import { formatCompact } from '@/lib/money'
import type { Lang } from '@/lib/preferences'
import type { Entry, WeekdayTotal } from '@/lib/types'
import PeriodBars, { type BarSeries } from '@/components/PeriodBars.vue'
import ChartLegend from '@/components/charts/ChartLegend.vue'
import SectionHead from '@/components/SectionHead.vue'

const BAR_KEYS = Array.from({ length: WEEKDAYS }, (_, index) => String(index + 1)) // ISO weekdays

const props = defineProps<{
  weekdays: WeekdayTotal[]
  direction: Entry['direction']
  currency: string
  days: number // the span's days so far, for the average per day
  isBusiness: boolean
}>()
const { t, locale } = useI18n()
const lang = computed(() => locale.value as Lang)

const income = computed(() => weekdaySeries(props.weekdays, 'income', props.currency))
const spending = computed(() => weekdaySeries(props.weekdays, 'spending', props.currency))
const { hidden, toggle } = useHiddenKeys()
const legend = computed<LegendItem[]>(() =>
  props.isBusiness
    ? BUSINESS_SERIES.map(({ key, color, labelKey }) => ({
        key,
        label: t(labelKey),
        color,
        mark: 'box',
        isHidden: hidden.value.has(key),
      }))
    : [],
)
// The design's colours: turnover teal against costs blush on a business's chart, as Home's.
const series = computed<BarSeries[]>(() => {
  if (props.isBusiness) {
    return BUSINESS_SERIES.map(({ key, color, direction }) => ({
      values: direction === 'income' ? income.value : spending.value,
      color,
      accent: color,
      isHidden: hidden.value.has(key),
    }))
  }
  const values = props.direction === 'income' ? income.value : spending.value
  return [{ values, color: 'var(--color-teal)', accent: props.direction === 'income' ? 'var(--pos)' : 'var(--chart)' }]
})
const busiest = computed(() => busiestDay(props.isBusiness ? income.value : (series.value[0]?.values ?? [])))
const busiestKey = computed(() => (busiest.value === null ? '' : (BAR_KEYS[busiest.value] ?? '')))
const note = computed(() => {
  if (busiest.value === null) return ''
  const day = weekdayNames(lang.value, 'long')[busiest.value] ?? ''
  if (!props.isBusiness) return t(`highlights.weekday.most.${props.direction}`, { day })
  const total = income.value.reduce((sum, value) => sum + value, 0)
  return t('home.business.busiest', { day, avg: formatCompact(perDay(total, props.days), props.currency) })
})
</script>

<template>
  <section class="flex flex-col gap-3" data-test="weekdays">
    <SectionHead :title="isBusiness ? $t('highlights.weekday.businessTitle') : $t('highlights.weekday.title')" />
    <ChartLegend v-if="legend.length" class="-ml-2 -mt-1" :items="legend" @toggle="toggle" />
    <PeriodBars
      :periods="BAR_KEYS"
      :series="series"
      :accent="busiestKey"
      :labels="weekdayNames(lang, 'short')"
      :titles="weekdayNames(lang, 'long')"
      :currency="currency"
    />
    <p v-if="note" class="m-0 text-[15px] text-muted">{{ note }}</p>
  </section>
</template>
