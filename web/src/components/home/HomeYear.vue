<script setup lang="ts">
// Home's last twelve months of spending on a card (board Desktop): bars or a line (the
// Batang/Garis switch) with this month accented and the average dashed, then how this month
// so far compares with the same days of last month, the change in bold. Its legend names
// the bars and the average (with its amount), and hides either when tapped.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { average, monthsFrom, seriesFor } from '@/lib/chart'
import { monthName } from '@/lib/dates'
import type { MonthlyTotals } from '@/lib/entries'
import { formatCompact } from '@/lib/money'
import { addMonths, currentMonth } from '@/lib/month'
import TrendChart from '@/components/charts/TrendChart.vue'

const MONTHS_SHOWN = 12

// lastMonthSoFar: spending on the same days of last month, for a like-for-like comparison.
const props = defineProps<{ monthly: MonthlyTotals; lastMonthSoFar: number; currency?: string }>()
const { t, locale } = useI18n()

const thisMonth = currentMonth()
const months = monthsFrom(addMonths(thisMonth, 1 - MONTHS_SHOWN), MONTHS_SHOWN)
const spending = computed(() => seriesFor(props.monthly.months, months, 'spending', props.currency))
const averageSpent = computed(() => average(spending.value))
const series = computed(() => [{ values: spending.value, color: 'var(--color-teal)', accent: 'var(--chart-brand)' }])

// null when there's nothing to compare: no spending yet, or none on last month's same days.
const change = computed(() => {
  const soFar = spending.value.at(-1) ?? 0
  if (!props.lastMonthSoFar || !soFar) return null
  return Math.round(((soFar - props.lastMonthSoFar) / props.lastMonthSoFar) * 100)
})
const names = computed(() => {
  const lang = locale.value
  return { month: monthName(lang, thisMonth), prev: monthName(lang, addMonths(thisMonth, -1)) }
})
</script>

<template>
  <TrendChart
    class="card px-6 py-[22px]"
    :periods="months"
    :series="series"
    :accent="thisMonth"
    :average="averageSpent"
    :currency="currency"
    :series-labels="[$t('common.spending')]"
    :average-label="$t('home.average', { amount: formatCompact(averageSpent, currency) })"
  >
    <template #title
      ><h2 class="m-0 text-[22px]">{{ $t('home.last12') }}</h2></template
    >
    <i18n-t v-if="change !== null" keypath="home.compare" tag="p" class="m-0 text-[15px] leading-snug" scope="global">
      <template #month>{{ names.month }}</template>
      <template #prev>{{ names.prev }}</template>
      <template #change>
        <b>{{ t(change <= 0 ? 'home.thriftier' : 'home.spendier', { pct: Math.abs(change) }) }}</b>
      </template>
    </i18n-t>
  </TrendChart>
</template>
