<script setup lang="ts">
// Home's last twelve months of spending: teal bars with this month accented and the
// average as a dashed line, then how this month so far compares with the same days of
// last month, the change in bold.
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
const props = defineProps<{ monthly: MonthlyTotals; lastMonthSoFar: number; currency?: string }>()
const { t, locale } = useI18n()

const thisMonth = currentMonth()
const months = monthsFrom(addMonths(thisMonth, 1 - MONTHS_SHOWN), MONTHS_SHOWN)
const spending = computed(() => seriesFor(props.monthly.months, months, 'spending', props.currency))
const averageSpent = computed(() => average(spending.value))
const series = computed(() => [{ values: spending.value, color: 'var(--color-teal)', accent: 'var(--chart)' }])

// null when there's nothing to compare: no spending yet, or none on last month's same days.
const change = computed(() => {
  const soFar = spending.value.at(-1) ?? 0
  if (!props.lastMonthSoFar || !soFar) return null
  return Math.round(((soFar - props.lastMonthSoFar) / props.lastMonthSoFar) * 100)
})
const names = computed(() => {
  const lang = locale.value as Lang
  return { month: monthName(lang, thisMonth), prev: monthName(lang, addMonths(thisMonth, -1)) }
})
</script>

<template>
  <section class="flex flex-col gap-3 border-t border-line pt-5">
    <SectionHead :title="$t('home.last12')">{{
      $t('home.average', { amount: formatCompact(averageSpent, currency) })
    }}</SectionHead>
    <MonthBars :months="months" :series="series" :accent="thisMonth" :average="averageSpent" :currency="currency" />
    <i18n-t v-if="change !== null" keypath="home.compare" tag="p" class="m-0 text-[15px] leading-snug" scope="global">
      <template #month>{{ names.month }}</template>
      <template #prev>{{ names.prev }}</template>
      <template #change>
        <b>{{ t(change <= 0 ? 'home.thriftier' : 'home.spendier', { pct: Math.abs(change) }) }}</b>
      </template>
    </i18n-t>
  </section>
</template>
