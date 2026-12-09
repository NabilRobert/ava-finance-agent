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
  <section class="flex flex-col gap-3 rounded-xs bg-brand px-[22px] py-5 text-on-brand md:gap-[18px] md:px-8 md:py-7">
    <span class="flex flex-wrap items-baseline justify-between gap-2">
      <span class="text-[13px] tracking-[0.06em] text-on-brand-muted uppercase md:text-[15px]">{{ label }}</span>
      <span v-if="change !== null" class="text-sm" :class="change >= 0 ? 'text-mint' : 'text-blush'">
        {{ change >= 0 ? '▲' : '▼' }} {{ $t('home.business.change', { pct: Math.abs(change), month: previousName }) }}
      </span>
    </span>
    <span class="relative w-fit">
      <span class="block animate-ink text-[38px] leading-none font-semibold tracking-[-0.02em] md:text-[56px]">
        {{ formatMoney(profit, currency) }}
      </span>
      <span class="pen-nib" />
    </span>
    <div class="flex flex-wrap gap-x-10 gap-y-2 text-[15px] md:text-[17px]">
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('home.business.turnover') }}</span>
        <span class="text-mint">+{{ formatMoney(income, currency) }}</span>
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('home.business.costs') }}</span
        >{{ formatMoney(spending, currency) }}
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('home.business.margin') }}</span
        >{{ margin }}%
      </span>
    </div>
  </section>
</template>
