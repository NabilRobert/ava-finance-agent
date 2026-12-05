<script setup lang="ts">
// Spending by month as bars: plain SVG, since twelve bars don't need a chart library.
import { computed } from 'vue'
import { barsFor } from '@/lib/chart'
import { formatMoney } from '@/lib/money'
import type { MonthTotal } from '@/lib/types'

const props = defineProps<{ totals: MonthTotal[]; since: string; months: number }>()
const bars = computed(() => barsFor(props.totals, props.since, props.months))
const CHART_HEIGHT = 120
const BAR_GAP = 4
</script>

<template>
  <figure class="rounded border border-stone-200 bg-white p-3">
    <figcaption class="mb-2 text-sm text-stone-600">Spending by month (rupiah)</figcaption>
    <svg
      :viewBox="`0 0 ${bars.length * 24} ${CHART_HEIGHT + 16}`"
      class="h-40 w-full"
      role="img"
      aria-label="Spending by month"
    >
      <g v-for="(bar, index) in bars" :key="bar.month">
        <rect
          :x="index * 24 + BAR_GAP / 2"
          :y="CHART_HEIGHT - (bar.heightPercent / 100) * CHART_HEIGHT"
          :width="24 - BAR_GAP"
          :height="(bar.heightPercent / 100) * CHART_HEIGHT"
          class="fill-sky-600"
        >
          <title>{{ bar.month }}: {{ formatMoney(bar.total, 'IDR') }}</title>
        </rect>
        <text :x="index * 24 + 12" :y="CHART_HEIGHT + 12" text-anchor="middle" class="fill-stone-500 text-[7px]">
          {{ bar.month.slice(5) }}
        </text>
      </g>
    </svg>
  </figure>
</template>
