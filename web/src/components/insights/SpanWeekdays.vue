<script setup lang="ts">
// Money per weekday over the span in focus, Monday first, with the day that has the most.
// A business sees turnover against costs, with the average turnover per day, as its Home
// shows for the last fourteen days; a person sees what the page's Out / In switch shows.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { weekdayNames } from '@/lib/dateRange'
import { busiestDay, perDay, WEEKDAYS, weekdaySeries } from '@/lib/highlights'
import { formatCompact } from '@/lib/money'
import type { Lang } from '@/lib/preferences'
import type { Entry, WeekdayTotal } from '@/lib/types'
import PeriodBars, { type BarSeries } from '@/components/PeriodBars.vue'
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
// The design's colours: turnover teal against costs blush on a business's chart, as Home's.
const series = computed<BarSeries[]>(() => {
  if (props.isBusiness) {
    return [
      { values: income.value, color: 'var(--color-teal)', accent: 'var(--color-teal)' },
      { values: spending.value, color: 'var(--color-blush)', accent: 'var(--color-blush)' },
    ]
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
