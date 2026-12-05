<script setup lang="ts">
// A business's last fourteen days (the design's business home): turnover in teal against
// costs in blush, day by day, with the busiest weekday and the average daily turnover.
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { average, busiestWeekday, dailyTotals, type DayTotal } from '@/lib/chart'
import { weekdayName } from '@/lib/dates'
import { loadRange } from '@/lib/entries'
import { formatCompact } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import SectionHead from '@/components/SectionHead.vue'

const DAYS_SHOWN = 14
const HEADROOM = 1.08

const props = defineProps<{ businessId: string }>()
const { t, locale } = useI18n()
const days = ref<DayTotal[]>([])
const lang = computed(() => locale.value as Lang)
const top = computed(() => Math.max(1, ...days.value.flatMap((d) => [d.income, d.spending])) * HEADROOM)
const height = (value: number): string => `${((value / top.value) * 100).toFixed(1)}%`
const summary = computed(() => {
  const busiest = busiestWeekday(days.value)
  if (busiest === null) return ''
  const avg = formatCompact(average(days.value.map((d) => d.income)))
  return t('home.business.busiest', { day: weekdayName(lang.value, busiest), avg })
})

async function load(): Promise<void> {
  const today = new Date().toISOString().slice(0, 10)
  const first = new Date(Date.now() - (DAYS_SHOWN - 1) * 86_400_000).toISOString().slice(0, 10)
  const list = await loadRange(props.businessId, { date_from: first, date_to: today })
  days.value = dailyTotals(list.entries, today, DAYS_SHOWN)
}

onMounted(load)
watch(() => props.businessId, load)
</script>

<template>
  <section v-if="days.length" class="flex flex-col gap-3 border-t border-line pt-5">
    <SectionHead :title="$t('home.business.days')">
      <span class="flex gap-3.5 text-sm">
        <span class="flex items-center gap-1.5"
          ><span class="size-2.5 bg-teal" />{{ $t('home.business.turnover') }}</span
        >
        <span class="flex items-center gap-1.5"><span class="size-2.5 bg-blush" />{{ $t('home.business.costs') }}</span>
      </span>
    </SectionHead>
    <div class="flex h-[130px] items-end gap-[5px] border-b border-line" role="img" :aria-label="summary">
      <div v-for="day in days" :key="day.date" class="flex h-full flex-1 items-end gap-px">
        <span
          class="flex-1 rounded-t-xs bg-teal transition-[height] duration-[400ms] ease-pen"
          :style="{ height: height(day.income) }"
        />
        <span
          class="flex-1 rounded-t-xs bg-blush transition-[height] duration-[400ms] ease-pen"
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
