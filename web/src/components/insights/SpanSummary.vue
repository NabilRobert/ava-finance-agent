<script setup lang="ts">
// The span in focus at a glance, as Home shows a month: the brand card (left over, out and
// in, or a business's profit) with its change against the span compared with, then quick
// stats: the category that changed most, how many entries, the biggest category and the
// biggest entry.
// Everything comes in through props; the page loads it (GET /api/entries/totals, /highlights).
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { categoryTotals } from '@/lib/categories'
import { biggestChange, biggestOf, directionTotal, entriesIn, topCategory, uncategorisedIn } from '@/lib/highlights'
import { formatCompact, formatMoney } from '@/lib/money'
import type { CategoryTotal, Entry, RangeHighlights } from '@/lib/types'
import BusinessCard from '@/components/home/BusinessCard.vue'
import MonthCard, { type CardFigure } from '@/components/MonthCard.vue'
import StatTiles, { type StatTile } from '@/components/StatTiles.vue'

const props = defineProps<{
  focusName: string // the span or bar in focus: "Desember 2026", "1 Okt – 8 Des"
  categories: CategoryTotal[] // the focus's totals per category
  beforeName: string // what it's compared with: "November 2026", "Desember 2025"
  beforeCategories: CategoryTotal[]
  highlights: RangeHighlights | null // null while it loads
  direction: Entry['direction'] // the stats follow the page's Out / In switch
  currency: string
  isBusiness: boolean
  isLoading?: boolean // before the span's totals arrive: the figures show as zeros
}>()
const { t } = useI18n()
const figure = ref<CardFigure>('net')

const spent = computed(() => directionTotal(props.categories, 'spending', props.currency))
const earned = computed(() => directionTotal(props.categories, 'income', props.currency))
const previous = computed(() => ({
  name: props.beforeName,
  spent: directionTotal(props.beforeCategories, 'spending', props.currency),
  earned: directionTotal(props.beforeCategories, 'income', props.currency),
}))

// The category that moved most against the span compared with: "+Rp300 rb · Makan".
function changeTile(): StatTile {
  const now = categoryTotals(props.categories, props.direction, props.currency)
  const change = biggestChange(now, categoryTotals(props.beforeCategories, props.direction, props.currency))
  const sign = change && change.change > 0 ? '+' : ''
  return {
    key: 'biggest-change',
    label: t('highlights.stats.biggestChange'),
    value: change ? `${sign}${formatCompact(change.change, props.currency)}` : '—',
    note: change?.category,
  }
}

const tiles = computed<StatTile[]>(() => {
  const counts = props.highlights?.counts ?? []
  const biggest = biggestOf(props.highlights?.biggest ?? [], props.direction, props.currency)[0]
  const top = topCategory(categoryTotals(props.categories, props.direction, props.currency))
  const missing = uncategorisedIn(counts)
  return [
    changeTile(),
    {
      key: 'entries',
      label: t('highlights.stats.entries'),
      value: props.highlights ? String(entriesIn(counts, props.currency)) : '…',
      note: missing ? t('highlights.stats.noCategory', { n: missing }) : undefined,
      isNoteAlert: missing > 0,
    },
    { key: 'top-category', label: t('highlights.stats.topCategory'), value: top ?? '—' },
    {
      key: 'biggest',
      label: t(`highlights.stats.biggest.${props.direction}`),
      value: biggest ? formatMoney(biggest.amount_minor, props.currency) : '—',
      note: biggest?.transaction_name,
    },
  ]
})
</script>

<template>
  <div class="grid items-stretch gap-4 lg:grid-cols-2 lg:gap-6">
    <BusinessCard
      v-if="isBusiness"
      :label="$t('home.business.label', { month: focusName })"
      :previous-name="beforeName"
      :income="earned"
      :spending="spent"
      :last-profit="previous.earned - previous.spent"
      :currency="currency"
      :is-loading="isLoading"
    />
    <MonthCard
      v-else
      v-model:figure="figure"
      :month="focusName"
      :spent="spent"
      :earned="earned"
      :currency="currency"
      :previous="previous"
      show-kept
      :is-loading="isLoading"
    />
    <StatTiles :tiles="tiles" :is-loading="isLoading" />
  </div>
</template>
