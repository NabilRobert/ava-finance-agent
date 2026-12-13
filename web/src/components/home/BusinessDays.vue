<script setup lang="ts">
// A business's last fourteen days (the design's business home): turnover in teal against
// costs in blush, day by day, with the busiest weekday and its share of the turnover. Its
// legend's items hide either series; the other then fills the height (chart-motion.css).
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { dailyTotals, incomeByWeekday, type DayTotal } from '@/lib/chart'
import { weekdayName } from '@/lib/dates'
import { loadRange } from '@/lib/entries'
import { busiestDay, shareOf } from '@/lib/highlights'
import { addDays } from '@/lib/dateRange'
import { BUSINESS_SERIES, useHiddenKeys, type LegendItem } from '@/lib/legend'
import { localIsoDate, shortDate } from '@/lib/month'
import ChartLegend from '@/components/charts/ChartLegend.vue'

const DAYS_SHOWN = 14
const HEADROOM = 1.08

const props = defineProps<{ businessId: string }>()
const { t, locale } = useI18n()
const days = ref<DayTotal[]>([])
const lang = computed(() => locale.value)
const { hidden, toggle } = useHiddenKeys()
const shownSeries = computed(() => BUSINESS_SERIES.filter(({ key }) => !hidden.value.has(key)))
const legend = computed<LegendItem[]>(() =>
  BUSINESS_SERIES.map(({ key, color, labelKey }) => ({
    key,
    label: t(labelKey),
    color,
    mark: 'box',
    isHidden: hidden.value.has(key),
  })),
)
const top = computed(
  () => Math.max(1, ...days.value.flatMap((d) => shownSeries.value.map(({ direction }) => d[direction]))) * HEADROOM,
)
const height = (value: number): string => `${((value / top.value) * 100).toFixed(1)}%`
const summary = computed(() => {
  const byWeekday = incomeByWeekday(days.value)
  const busiest = busiestDay(byWeekday)
  if (busiest === null) return ''
  return t('home.business.busiest', { day: weekdayName(lang.value, busiest), pct: shareOf(byWeekday, busiest) })
})

async function load(): Promise<void> {
  const today = localIsoDate()
  const first = addDays(today, 1 - DAYS_SHOWN)
  const list = await loadRange(props.businessId, { date_from: first, date_to: today })
  days.value = dailyTotals(list.entries, today, DAYS_SHOWN)
}

onMounted(load)
watch(() => props.businessId, load)
</script>

<template>
  <section
    v-if="days.length"
    class="card flex flex-col gap-2 rounded-[20px] px-4 pt-3 pb-2 md:gap-3 md:rounded-3xl md:px-6 md:py-[22px]"
  >
    <div class="flex items-center justify-between gap-3">
      <h2 class="m-0 font-sans text-[15px] font-bold md:font-display md:text-[22px] md:font-normal">
        {{ $t('home.business.days') }}
      </h2>
      <ChartLegend class="-mr-2" :items="legend" @toggle="toggle" />
    </div>
    <div
      class="flex h-11 items-end gap-1 border-b border-line md:h-[130px] md:gap-[5px]"
      role="img"
      :aria-label="summary"
    >
      <div v-for="day in days" :key="day.date" class="flex h-full flex-1 items-end gap-px">
        <span
          v-for="{ key, color, direction } in BUSINESS_SERIES"
          :key="key"
          class="flex-1 rounded-t-[3px] transition-[height,flex-grow,opacity] duration-[400ms] ease-pen md:rounded-t-lg"
          :class="{ 'grow-0 opacity-0': hidden.has(key) }"
          :style="{ height: hidden.has(key) ? '0%' : height(day[direction]), background: color }"
        />
      </div>
    </div>
    <div class="flex justify-between gap-2 text-xs text-muted">
      <span>{{ shortDate(days[0]!.date, lang) }}</span>
      <span class="text-center">{{ summary }}</span>
      <span>{{ shortDate(days.at(-1)!.date, lang) }}</span>
    </div>
  </section>
</template>
