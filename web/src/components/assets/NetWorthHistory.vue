<script setup lang="ts">
// "Riwayat" (board Aset): net worth at each month's end since the first holding, plus today,
// as the app's own line (PeriodBars, drawn solid and fitted to its range), today's dot in the
// accent colour, with the sentence over it saying where it started and where it is now.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { WorthHistory } from '@/lib/assets'
import { historyChart, historyLabel, historySummary } from '@/lib/worthHistory'
import PeriodBars from '@/components/charts/PeriodBars.vue'

const props = defineProps<{ history: WorthHistory }>()
const { t, locale } = useI18n()
const home = computed(() => props.history.home_currency)
const chart = computed(() => historyChart(props.history.points, t, locale.value))
const summary = computed(() => historySummary(props.history.points, t, locale.value, home.value))
const series = computed(() => [
  { values: chart.value.values, color: 'var(--color-brand)', accent: 'var(--color-plum)' },
])
</script>

<template>
  <section class="card flex flex-col gap-2.5 px-[22px] py-5" data-test="history">
    <div class="flex items-baseline justify-between gap-2.5">
      <h2 class="m-0 text-xl">{{ $t('assets.history.title') }}</h2>
      <span class="text-[13px] text-muted">{{ $t('assets.history.note') }}</span>
    </div>
    <span class="-mt-1 text-sm text-muted" data-test="history-summary">{{ summary }}</span>
    <PeriodBars
      shape="line"
      fitted
      solid
      :periods="chart.periods"
      :series="series"
      :accent="chart.periods.at(-1)"
      :labels="chart.labels"
      :titles="[historyLabel(history.points, t, locale, home)]"
    />
  </section>
</template>
