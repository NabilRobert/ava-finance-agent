<script setup lang="ts">
// Home's last twelve months of spending, with the average as a dashed line, and how this
// month so far compares with the same days of last month.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { average, monthsFrom, seriesFor } from '@/lib/chart'
import { monthName } from '@/lib/dates'
import type { MonthlyTotals } from '@/lib/entries'
import { formatCompact } from '@/lib/money'
import { addMonths, currentMonth } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import MonthBars from '@/components/MonthBars.vue'
import SectionHead from '@/components/SectionHead.vue'

const MONTHS_SHOWN = 12

// lastMonthSoFar: spending on the same days of last month, for a like-for-like comparison.
const props = defineProps<{ monthly: MonthlyTotals; lastMonthSoFar: number }>()
const { t, locale } = useI18n()

const thisMonth = currentMonth()
const months = monthsFrom(addMonths(thisMonth, 1 - MONTHS_SHOWN), MONTHS_SHOWN)
const spending = computed(() => seriesFor(props.monthly.months, months, 'spending'))
const averageSpent = computed(() => average(spending.value))

const comparison = computed(() => {
  const soFar = spending.value.at(-1) ?? 0
  if (!props.lastMonthSoFar || !soFar) return ''
  const change = Math.round(((soFar - props.lastMonthSoFar) / props.lastMonthSoFar) * 100)
  const lang = locale.value as Lang
  const names = { month: monthName(lang, thisMonth), prev: monthName(lang, addMonths(thisMonth, -1)) }
  return t(change <= 0 ? 'home.thrifty' : 'home.spendier', { ...names, pct: Math.abs(change) })
})
</script>

<template>
  <section class="flex flex-col gap-3 border-t border-line pt-5">
    <SectionHead :title="$t('home.last12')">{{
      $t('home.average', { amount: formatCompact(averageSpent) })
    }}</SectionHead>
    <MonthBars :months="months" :series="[{ values: spending, color: 'var(--chart)' }]" :average="averageSpent" />
    <p v-if="comparison" class="m-0 text-[15px] leading-snug">{{ comparison }}</p>
  </section>
</template>
