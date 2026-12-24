<script setup lang="ts">
// What's left this month in Home's phone header (board Main): "Sisa Desember", the amount
// rolling in, what's left as a share of income (outcome, from lib/highlights.ts:
// incomeShareWords; null with no income), and how spending so far compares with the same
// days of last month. isLoading:
// the amount shows as zeros and rolls in once the month has loaded.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { moneyText } from '@/lib/money'
import OdometerAmount from '@/components/ui/OdometerAmount.vue'

// change: spending so far against last month's same days, in percent; null with nothing to compare.
const props = defineProps<{
  monthName: string
  previousName: string
  leftover: number
  currency: string
  change: number | null
  outcome?: string | null
  isLoading?: boolean
}>()
const { t } = useI18n()
const changeText = computed(() => {
  if (props.change === null || props.change === 0) return ''
  const key = props.change > 0 ? 'home.paceMore' : 'home.paceLess'
  return t(key, { pct: Math.abs(props.change), month: props.previousName })
})
</script>

<template>
  <div class="@container flex flex-col items-center gap-1.5 text-center">
    <span class="kicker text-on-brand-muted!">{{ $t('home.leftOf', { month: monthName }) }}</span>
    <OdometerAmount
      class="font-display text-[42px] leading-[1.1] whitespace-nowrap"
      :text="moneyText(leftover, currency, isLoading)"
      :is-loading="isLoading"
    />
    <span v-if="outcome" class="text-sm font-semibold text-on-brand-muted" data-test="outcome-share">{{
      outcome
    }}</span>
    <span v-if="changeText" class="mt-1 rounded-[14px] bg-gold/18 px-3 py-[5px] text-[13px] font-semibold text-gold">{{
      changeText
    }}</span>
  </div>
</template>
