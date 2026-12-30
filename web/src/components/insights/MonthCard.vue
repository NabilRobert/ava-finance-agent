<script setup lang="ts">
// The period at a glance on the brand card (component sheet: MonthCard): what's left (income
// minus spending), or only what went out or came in, picked on its switch (FigureSwitch.vue;
// Total by default). The figure is in the theme's display face, spending and income under it.
// Wawasan also passes `previous`, the span it compares with, for the shown figure's change,
// and both pages pass `showShares`, for what was spent and what's left as shares of income
// (lib/highlights.ts: incomeShareWords). `large` is Home's desktop card (board
// Desktop): roomier, a 52px figure and the long heading ("Desember · sisa bulan ini").
// isLoading: the figures show as zeros and roll in once the period has loaded.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { FIGURE_INK, figureAmount, figureText, type CardFigure } from '@/lib/cardFigure'
import { incomeShareWords, percentChange } from '@/lib/highlights'
import { formatCompact, moneyText } from '@/lib/money'
import OdometerAmount from '@/components/ui/OdometerAmount.vue'
import FigureSwitch from './FigureSwitch.vue'

export interface ComparedSpan {
  name: string // "November", "Des 2025"
  spent: number
  earned: number
}

// month: the period's words for the heading, "Desember · sisa" or "Desember · keluar"; the
// short form at every width, so the switch fits beside it.
const props = defineProps<{
  month: string
  spent: number
  earned: number
  currency?: string
  previous?: ComparedSpan | null
  showShares?: boolean
  isLoading?: boolean
  large?: boolean
}>()
const figure = defineModel<CardFigure>('figure', { default: 'net' })
const { t } = useI18n()

const shown = computed(() => figureText(figure.value, props, props.currency, props.isLoading))
const shares = computed(() =>
  props.showShares ? incomeShareWords(props.earned, props.spent, t) : { spent: null, outcome: null },
)
// The shown figure against the same figure in `previous`; spending going up is the bad way.
const change = computed(() => {
  if (!props.previous) return null
  const now = figureAmount(figure.value, props)
  const before = figureAmount(figure.value, props.previous)
  const pct = percentChange(now, before)
  if (pct === null) return null
  const isWorse = figure.value === 'spending' ? now > before : now < before
  // What's left can cross zero (+2 jt to −1 jt), where a percent means little: say the money.
  const text =
    figure.value === 'net'
      ? t('highlights.changeBy', {
          amount: formatCompact(Math.abs(now - before), props.currency),
          month: props.previous.name,
        })
      : t('home.business.change', { pct: Math.abs(pct), month: props.previous.name })
  return { isUp: now > before, isWorse, text }
})
const heading = computed(() =>
  figure.value === 'net'
    ? t(props.large ? 'home.leftMonth' : 'home.leftShort', { month: props.month })
    : t(`home.card.${figure.value}`, { month: props.month }),
)
</script>

<template>
  <section
    class="@container flex flex-col bg-pattern-brand text-on-brand"
    :class="large ? 'gap-[18px] rounded-[28px] px-8 py-7' : 'gap-3.5 rounded-3xl px-6 py-[22px]'"
  >
    <!-- With larger text on a phone the switch wraps under the heading, not squeezing it. -->
    <div class="flex flex-wrap items-center justify-between gap-2">
      <span class="kicker text-on-brand-muted!">{{ heading }}</span>
      <FigureSwitch v-model="figure" :large="large" />
    </div>
    <OdometerAmount
      :key="figure"
      class="font-display whitespace-nowrap"
      :class="[
        large ? 'text-[52px] leading-[1.05]' : 'text-[clamp(28px,11cqi,36px)] leading-[1.1] @container',
        FIGURE_INK[figure],
      ]"
      :text="shown"
      :is-loading="isLoading"
      data-test="net"
    />
    <div class="flex font-semibold" :class="large ? 'gap-10 text-[17px]' : 'gap-7 text-[15px]'">
      <span class="flex flex-col gap-0.5">
        <span class="font-medium text-on-brand-muted" :class="large ? 'text-sm' : 'text-[13px]'">{{
          $t('common.spending')
        }}</span>
        <OdometerAmount
          class="text-neg-on-brand"
          :text="moneyText(spent, currency, isLoading)"
          :is-loading="isLoading"
        />
        <span
          v-if="shares.spent && !isLoading"
          class="font-medium text-on-brand-muted"
          :class="large ? 'text-sm' : 'text-[13px]'"
          data-test="spent-share"
          >{{ shares.spent }}</span
        >
      </span>
      <span class="flex flex-col gap-0.5 text-mint">
        <span class="font-medium text-on-brand-muted" :class="large ? 'text-sm' : 'text-[13px]'">{{
          $t('common.income')
        }}</span>
        <OdometerAmount :text="`+${moneyText(earned, currency, isLoading)}`" :is-loading="isLoading" />
      </span>
    </div>
    <div
      v-if="!isLoading && (change || shares.outcome)"
      class="flex flex-wrap gap-x-5 gap-y-1 text-sm"
      data-test="card-notes"
    >
      <span v-if="change" :class="change.isWorse ? 'text-neg-on-brand' : 'text-mint'">
        {{ change.isUp ? '▲' : '▼' }} {{ change.text }}
      </span>
      <span v-if="shares.outcome" class="text-on-brand-muted" data-test="outcome-share">{{ shares.outcome }}</span>
    </div>
  </section>
</template>
