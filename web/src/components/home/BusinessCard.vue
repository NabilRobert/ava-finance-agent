<script setup lang="ts">
// A business's month on the brand card (the design's business home): net profit written
// in, its change from last month (or, on Wawasan, the span it's compared with), then
// turnover, costs and margin.
import { computed } from 'vue'
import { percentChange } from '@/lib/highlights'
import { formatMoney } from '@/lib/money'

const props = defineProps<{
  label: string
  previousName: string
  income: number
  spending: number
  lastProfit: number | null
  currency?: string
}>()
const profit = computed(() => props.income - props.spending)
const margin = computed(() => (props.income ? Math.round((profit.value / props.income) * 100) : 0))
// The change from last month's profit; none when last month made nothing to compare with.
const change = computed(() => (props.lastProfit === null ? null : percentChange(profit.value, props.lastProfit)))
</script>

<template>
  <section class="flex flex-col gap-4 rounded-3xl bg-pattern-brand px-7 py-6 text-on-brand">
    <span class="flex flex-wrap items-baseline justify-between gap-2">
      <span class="kicker text-on-brand-muted!">{{ label }}</span>
      <span
        v-if="change !== null"
        class="rounded-xl px-2.5 py-1 text-[13px] font-semibold"
        :class="change >= 0 ? 'bg-mint/16 text-mint' : 'bg-neg-on-brand/16 text-neg-on-brand'"
      >
        {{ change >= 0 ? '▲' : '▼' }} {{ $t('home.business.change', { pct: Math.abs(change), month: previousName }) }}
      </span>
    </span>
    <span class="font-display text-[clamp(32px,9vw,44px)] leading-[1.05] whitespace-nowrap">{{
      formatMoney(profit, currency)
    }}</span>
    <div class="flex flex-wrap gap-x-10 gap-y-2 text-base font-semibold">
      <span class="flex flex-col gap-0.5 text-mint">
        <span class="text-[13px] font-medium text-on-brand-muted">{{ $t('home.business.turnover') }}</span>
        +{{ formatMoney(income, currency) }}
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-[13px] font-medium text-on-brand-muted">{{ $t('home.business.costs') }}</span>
        <span class="text-neg-on-brand">{{ formatMoney(spending, currency) }}</span>
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-[13px] font-medium text-on-brand-muted">{{ $t('home.business.margin') }}</span>
        {{ margin }}%
      </span>
    </div>
  </section>
</template>
