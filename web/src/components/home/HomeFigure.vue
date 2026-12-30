<script setup lang="ts">
// The month's big number in Home's phone header (board Main), with the switch that picks it:
// what's left (the first choice), only what went out, or only what came in. The words around
// it follow the choice: the heading, the share of income (shares, from lib/highlights.ts:
// incomeShareWords; none for income itself), and how spending so far compares with the same
// days of last month, which says nothing about income, so it goes there. isLoading: the
// amount shows as zeros and rolls in once the month has loaded.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { FIGURE_INK, figureText, type CardFigure } from '@/lib/cardFigure'
import type { IncomeShareWords } from '@/lib/highlights'
import FigureSwitch from '@/components/insights/FigureSwitch.vue'
import OdometerAmount from '@/components/ui/OdometerAmount.vue'

// change: spending so far against last month's same days, in percent; null with nothing to compare.
const props = defineProps<{
  monthName: string
  previousName: string
  spent: number
  earned: number
  currency: string
  change: number | null
  shares: IncomeShareWords
  isLoading?: boolean
}>()
const figure = defineModel<CardFigure>('figure', { default: 'net' })
const { t } = useI18n()
const heading = computed(() =>
  t(figure.value === 'net' ? 'home.leftOf' : `home.card.${figure.value}`, { month: props.monthName }),
)
const share = computed(() => {
  if (figure.value === 'income') return null
  return figure.value === 'spending' ? props.shares.spent : props.shares.outcome
})
const changeText = computed(() => {
  if (figure.value === 'income' || !props.change) return ''
  const key = props.change > 0 ? 'home.paceMore' : 'home.paceLess'
  return t(key, { pct: Math.abs(props.change), month: props.previousName })
})
</script>

<template>
  <div class="@container flex flex-col items-center gap-1.5 text-center">
    <FigureSwitch v-model="figure" class="mb-1.5" large />
    <span class="kicker text-on-brand-muted!" data-test="figure-heading">{{ heading }}</span>
    <OdometerAmount
      :key="figure"
      class="font-display text-[42px] leading-[1.1] whitespace-nowrap"
      :class="FIGURE_INK[figure]"
      :text="figureText(figure, { spent, earned }, currency, isLoading)"
      :is-loading="isLoading"
      data-test="phone-figure"
    />
    <span v-if="share" class="text-sm font-semibold text-on-brand-muted" data-test="figure-share">{{ share }}</span>
    <span
      v-if="changeText"
      class="mt-1 rounded-[14px] bg-gold/18 px-3 py-[5px] text-[13px] font-semibold text-gold"
      data-test="figure-change"
      >{{ changeText }}</span
    >
  </div>
</template>
