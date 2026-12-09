<script setup lang="ts">
// A business's last fourteen days (the design's business home): turnover in teal against
// costs in blush, day by day, with the busiest weekday and the average daily turnover.
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { average, busiestWeekday, dailyTotals, type DayTotal } from '@/lib/chart'
import { weekdayName } from '@/lib/dates'
import { loadRange } from '@/lib/entries'
import { formatCompact } from '@/lib/money'
import { addDays } from '@/lib/dateRange'
import { localIsoDate, shortDate } from '@/lib/month'

const DAYS_SHOWN = 14
const HEADROOM = 1.08

const props = defineProps<{ businessId: string }>()
const { t, locale } = useI18n()
const days = ref<DayTotal[]>([])
const lang = computed(() => locale.value)
const top = computed(() => Math.max(1, ...days.value.flatMap((d) => [d.income, d.spending])) * HEADROOM)
const height = (value: number): string => `${((value / top.value) * 100).toFixed(1)}%`
const summary = computed(() => {
  const busiest = busiestWeekday(days.value)
  if (busiest === null) return ''
  const avg = formatCompact(average(days.value.map((d) => d.income)))
  return t('home.business.busiest', { day: weekdayName(lang.value, busiest), avg })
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
      <span class="flex gap-3 text-xs text-muted md:gap-3.5 md:text-sm">
        <span class="flex items-center gap-[5px]"
          ><span class="size-[9px] rounded-[3px] bg-teal" />{{ $t('home.business.turnover') }}</span
        >
        <span class="flex items-center gap-[5px]"
          ><span class="size-[9px] rounded-[3px] bg-blush" />{{ $t('home.business.costs') }}</span
        >
      </span>
    </div>
    <div
      class="flex h-11 items-end gap-1 border-b border-line md:h-[130px] md:gap-[5px]"
      role="img"
      :aria-label="summary"
    >
      <div v-for="day in days" :key="day.date" class="flex h-full flex-1 items-end gap-px">
        <span
          class="flex-1 rounded-t-[3px] bg-teal transition-[height] duration-[400ms] ease-pen md:rounded-t-lg"
          :style="{ height: height(day.income) }"
        />
        <span
          class="flex-1 rounded-t-[3px] bg-blush transition-[height] duration-[400ms] ease-pen md:rounded-t-lg"
          :style="{ height: height(day.spending) }"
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
