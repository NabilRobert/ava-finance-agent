<script setup lang="ts">
// "Laju bulan ini" on Home's desktop (board Desktop): this month's spending added up day by
// day against all of last month, with the two totals at today in a sentence under the chart.
// It loads its own day totals, from last month's first day to today, so Home's other
// requests stay as they are. Its legend's items hide either line.
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { runningTotals } from '@/lib/chart'
import { monthName } from '@/lib/dates'
import { loadTotals } from '@/lib/entries'
import { formatMoney } from '@/lib/money'
import { addMonths, currentMonth, lastDayOf, localIsoDate } from '@/lib/month'
import type { PeriodTotal } from '@/lib/types'
import { useHiddenKeys, type LegendItem } from '@/lib/legend'
import ChartLegend from '@/components/charts/ChartLegend.vue'
import PaceChart from '@/components/charts/PaceChart.vue'

const props = defineProps<{ businessId: string | null; currency: string }>()
const { t, locale } = useI18n()
const totals = ref<PeriodTotal[] | null>(null)

const thisMonth = currentMonth()
const lastMonth = addMonths(thisMonth, -1)
const today = Number(localIsoDate().slice(8, 10))
const daysInMonth = Number(lastDayOf(thisMonth).slice(8, 10))
const daysLastMonth = Number(lastDayOf(lastMonth).slice(8, 10))

const soFar = computed(() => runningTotals(totals.value ?? [], thisMonth, today, props.currency))
const last = computed(() => runningTotals(totals.value ?? [], lastMonth, daysLastMonth, props.currency))
const words = computed(() => {
  const money = (value: number): string => formatMoney(value, props.currency)
  return {
    month: monthName(locale.value, thisMonth),
    prev: monthName(locale.value, lastMonth),
    day: today,
    amount: money(soFar.value.at(-1) ?? 0),
    prevSoFar: money(last.value[Math.min(today, daysLastMonth) - 1] ?? 0),
    prevTotal: money(last.value.at(-1) ?? 0),
  }
})

async function load(): Promise<void> {
  try {
    const range = { from: `${lastMonth}-01`, to: localIsoDate() }
    totals.value = (await loadTotals(props.businessId, range, 'day')).periods
  } catch {
    totals.value = null // the section hides; the rest of Home doesn't depend on it
  }
}

onMounted(load)
watch(() => props.businessId, load)

const { hidden, toggle } = useHiddenKeys()
const legend = computed<LegendItem[]>(() => [
  {
    key: 'thisMonth',
    label: words.value.month,
    color: 'var(--color-plum)',
    mark: 'dash',
    isHidden: hidden.value.has('thisMonth'),
  },
  {
    key: 'lastMonth',
    label: words.value.prev,
    color: 'var(--other)',
    mark: 'dots',
    isHidden: hidden.value.has('lastMonth'),
  },
])
</script>

<template>
  <section v-if="totals" class="card flex flex-col gap-3 px-6 pt-[22px] pb-[18px]">
    <div class="flex flex-wrap items-baseline gap-x-6 gap-y-1">
      <h2 class="m-0 text-[22px]">{{ $t('charts.pace') }}</h2>
      <span class="text-sm text-muted">{{ $t('charts.paceNote') }}</span>
      <ChartLegend class="-mr-2 ml-auto" :items="legend" @toggle="toggle" />
    </div>
    <PaceChart
      v-for="isCompact in [false, true]"
      :key="String(isCompact)"
      :class="isCompact ? 'md:hidden' : 'max-md:hidden'"
      :compact="isCompact"
      :this-month="soFar"
      :last-month="last"
      :days-in-month="daysInMonth"
      :currency="currency"
      :label="t('charts.paceAria', words)"
      :is-this-month-hidden="hidden.has('thisMonth')"
      :is-last-month-hidden="hidden.has('lastMonth')"
    />
    <i18n-t keypath="charts.paceSummary" tag="p" class="m-0 text-sm text-muted" scope="global">
      <template #day>{{ words.day }}</template>
      <template #amount
        ><b class="text-neg">{{ words.amount }}</b></template
      >
      <template #prev>{{ words.prev }}</template>
      <template #prevSoFar>{{ words.prevSoFar }}</template>
      <template #prevTotal>{{ words.prevTotal }}</template>
    </i18n-t>
  </section>
</template>
