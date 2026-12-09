<script setup lang="ts">
// The period at a glance on the brand card: what's left (income minus spending), or only
// what went out, or only what came in, picked on the card's own switch (Total by default).
// The figure is written in with a pen nib, then spent and earned under it. On a phone the
// design puts both on one line, income in compact form. The big figure scales with the
// card's width (13cqi, at most the design's size): a figure takes about 0.5em a character,
// so up to 15 characters (Rp1.000.000.000) stay inside.
//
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
  <section
    class="@container flex flex-col gap-3 rounded-xs bg-brand px-[22px] py-5 text-on-brand md:gap-[18px] md:px-8 md:py-7"
  >
    <div class="flex items-center justify-between gap-3">
      <span class="text-[13px] tracking-[0.06em] text-on-brand-muted uppercase md:text-[15px]">
        {{ heading }}
      </span>
      <!-- The picked option is brand on white: brand-ink turns light in dark mode. -->
      <span class="flex shrink-0 rounded-xs bg-white/10 p-0.5" role="radiogroup" :aria-label="$t('home.card.show')">
        <button
          v-for="option in FIGURES"
          :key="option"
          role="radio"
          :aria-checked="figure === option"
          class="rounded-xs px-2 py-1 text-[13px] transition duration-(--dur-ui) md:px-2.5 md:text-sm"
          :class="figure === option ? 'bg-white font-semibold text-brand' : 'text-on-brand-muted hover:text-on-brand'"
          :data-test="`card-${option}`"
          @click="figure = option"
        >
          {{ $t(`home.card.figures.${option}`) }}
        </button>
      </span>
    </div>
    <span class="relative w-fit">
      <span
        :key="figure"
        class="block animate-ink text-[clamp(24px,13cqi,38px)] leading-none font-semibold whitespace-nowrap tracking-[-0.02em] md:text-[clamp(28px,13cqi,56px)]"
        :class="figure === 'income' ? 'text-mint' : ''"
        data-test="net"
      >
        {{ shown }}
      </span>
      <span class="pen-nib" />
    </span>
    <div class="flex gap-3 text-[15px] md:hidden">
      <span
        ><span class="text-on-brand-muted">{{ $t('common.out') }}</span> {{ formatMoney(spent, currency) }}</span
      >
      <span class="text-mint">+{{ formatCompact(earned, currency) }}</span>
    </div>
    <div class="flex gap-10 text-[17px] max-md:hidden">
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('common.spending') }}</span
        >{{ formatMoney(spent, currency) }}
      </span>
      <span class="flex flex-col gap-0.5">
        <span class="text-sm text-on-brand-muted">{{ $t('common.income') }}</span>
        <span class="text-mint">+{{ formatMoney(earned, currency) }}</span>
      </span>
    </div>
    <div v-if="change || kept !== null" class="flex flex-wrap gap-x-5 gap-y-1 text-sm" data-test="card-notes">
      <span v-if="change" :class="change.isWorse ? 'text-blush' : 'text-mint'">
        {{ change.isUp ? '▲' : '▼' }} {{ change.text }}
      </span>
      <span v-if="kept !== null" class="text-on-brand-muted">{{ $t('highlights.kept', { pct: kept }) }}</span>
    </div>
  </section>
</template>
