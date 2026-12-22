<script setup lang="ts">
// A business's month on the brand card (the design's business home): net profit written
// in, its change from last month (or, on Wawasan, the span it's compared with), then
// turnover, costs and margin. bare: inside Home's phone header (board BusinessHome), which
// already gives the brand colour, so no card of its own and a smaller figure. isLoading: the
// figures show as zeros and roll in once the period has loaded.
import { computed } from 'vue'
import { percentChange } from '@/lib/highlights'
import { moneyText } from '@/lib/money'
import OdometerAmount from '@/components/ui/OdometerAmount.vue'

const props = defineProps<{
  label: string
  previousName: string
  income: number
  spending: number
  lastProfit: number | null
  currency?: string
  bare?: boolean
  isLoading?: boolean
}>()
const profit = computed(() => props.income - props.spending)
const margin = computed(() => (props.income ? Math.round((profit.value / props.income) * 100) : 0))
// The change from last month's profit; none when last month made nothing to compare with.
const change = computed(() => (props.lastProfit === null ? null : percentChange(profit.value, props.lastProfit)))
</script>

<template>
  <section
    class="@container flex flex-col text-on-brand"
    :class="bare ? 'gap-2' : 'gap-4 rounded-3xl bg-pattern-brand px-7 py-6'"
  >
    <span class="flex flex-wrap items-baseline justify-between gap-2">
      <span class="kicker text-on-brand-muted!">{{ label }}</span>
      <span
        v-if="change !== null && !isLoading"
        class="rounded-xl px-2.5 py-1 text-[13px] font-semibold"
        :class="change >= 0 ? 'bg-mint/16 text-mint' : 'bg-neg-on-brand/16 text-neg-on-brand'"
      >
        {{ change >= 0 ? '▲' : '▼' }} {{ $t('home.business.change', { pct: Math.abs(change), month: previousName }) }}
      </span>
    </span>
    <OdometerAmount
      class="font-display leading-[1.05] whitespace-nowrap"
      :class="bare ? 'text-[34px]' : 'text-[clamp(32px,9vw,44px)]'"
      :text="moneyText(profit, currency, isLoading)"
      :is-loading="isLoading"
    />
    <div
      class="flex flex-wrap gap-x-10 gap-y-2 font-semibold"
      :class="bare ? 'mt-0.5 border-t border-on-brand/18 pt-2.5 text-[15px] [&>span]:flex-1' : 'text-base'"
    >
      <span class="flex flex-col gap-0.5 text-mint">
        <span class="text-[13px] font-medium text-on-brand-muted">{{ $t('home.business.turnover') }}</span>
        <OdometerAmount :text="`+${moneyText(income, currency, isLoading)}`" :is-loading="isLoading" />
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-[13px] font-medium text-on-brand-muted">{{ $t('home.business.costs') }}</span>
        <OdometerAmount
          class="text-neg-on-brand"
          :text="moneyText(spending, currency, isLoading)"
          :is-loading="isLoading"
        />
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-[13px] font-medium text-on-brand-muted">{{ $t('home.business.margin') }}</span>
        <OdometerAmount :text="`${margin}%`" :is-loading="isLoading" />
      </span>
    </div>
  </section>
</template>
