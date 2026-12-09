<script setup lang="ts">
// The period at a glance on the brand card (component sheet: MonthCard): what's left (income
// minus spending), or only what went out or came in, picked on the card's own switch (Total
// by default). The figure is in the theme's display face, spending and income under it.
// Wawasan also passes `previous`, the span it compares with, for the shown figure's change,
// and `showKept`, for the share of income left over.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { keptShare, percentChange } from '@/lib/highlights'
import { formatCompact, formatMoney } from '@/lib/money'

export type CardFigure = 'net' | 'spending' | 'income'
export interface ComparedSpan {
  name: string // "November", "Des 2025"
  spent: number
  earned: number
}
const FIGURES: CardFigure[] = ['net', 'spending', 'income']

// month: the period's words for the heading, "Desember · sisa" or "Desember · keluar"; the
// short form at every width, so the switch fits beside it.
const props = defineProps<{
  month: string
  spent: number
  earned: number
  currency?: string
  previous?: ComparedSpan | null
  showKept?: boolean
}>()
const figure = defineModel<CardFigure>('figure', { default: 'net' })
const { t } = useI18n()

const shown = computed(() => {
  if (figure.value === 'spending') return formatMoney(props.spent, props.currency)
  if (figure.value === 'income') return `+${formatMoney(props.earned, props.currency)}`
  return formatMoney(props.earned - props.spent, props.currency)
})
const kept = computed(() => (props.showKept ? keptShare(props.earned, props.spent) : null))
// The shown figure against the same figure in `previous`; spending going up is the bad way.
const change = computed(() => {
  if (!props.previous) return null
  const { spent, earned } = props.previous
  const now = { net: props.earned - props.spent, spending: props.spent, income: props.earned }[figure.value]
  const before = { net: earned - spent, spending: spent, income: earned }[figure.value]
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
    ? t('home.leftShort', { month: props.month })
    : t(`home.card.${figure.value}`, { month: props.month }),
)
</script>

<template>
  <section class="flex flex-col gap-3.5 rounded-3xl bg-pattern-brand px-6 py-[22px] text-on-brand">
    <div class="flex items-center justify-between gap-2">
      <span class="kicker text-on-brand-muted!">{{ heading }}</span>
      <span
        class="flex shrink-0 rounded-xl bg-on-brand/12 p-[3px]"
        role="radiogroup"
        :aria-label="$t('home.card.show')"
      >
        <button
          v-for="option in FIGURES"
          :key="option"
          type="button"
          role="radio"
          :aria-checked="figure === option"
          class="rounded-[9px] px-[9px] py-1 text-xs transition-colors duration-(--dur-ui)"
          :class="
            figure === option ? 'bg-gold font-bold text-on-gold' : 'font-medium text-on-brand-muted hover:text-on-brand'
          "
          :data-test="`card-${option}`"
          @click="figure = option"
        >
          {{ $t(`home.card.figures.${option}`) }}
        </button>
      </span>
    </div>
    <span
      :key="figure"
      class="font-display text-[clamp(28px,11cqi,36px)] leading-[1.1] whitespace-nowrap @container"
      :class="{ 'text-neg-on-brand': figure === 'spending', 'text-mint': figure === 'income' }"
      data-test="net"
      >{{ shown }}</span
    >
    <div class="flex gap-7 text-[15px] font-semibold">
      <span class="flex flex-col gap-0.5">
        <span class="text-[13px] font-medium text-on-brand-muted">{{ $t('common.spending') }}</span>
        <span class="text-neg-on-brand">{{ formatMoney(spent, currency) }}</span>
      </span>
      <span class="flex flex-col gap-0.5 text-mint">
        <span class="text-[13px] font-medium text-on-brand-muted">{{ $t('common.income') }}</span>
        +{{ formatMoney(earned, currency) }}
      </span>
    </div>
    <div v-if="change || kept !== null" class="flex flex-wrap gap-x-5 gap-y-1 text-sm" data-test="card-notes">
      <span v-if="change" :class="change.isWorse ? 'text-neg-on-brand' : 'text-mint'">
        {{ change.isUp ? '▲' : '▼' }} {{ change.text }}
      </span>
      <span v-if="kept !== null" class="text-on-brand-muted">{{ $t('highlights.kept', { pct: kept }) }}</span>
    </div>
  </section>
</template>
