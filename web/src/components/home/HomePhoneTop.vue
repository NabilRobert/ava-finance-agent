<script setup lang="ts">
// The top of Home on a phone, personal view (board Main): the brand header with what's left
// this month, or only what was spent or came in (HomeFigure.vue), the income and spending
// tiles overlapping its bottom edge (spending with its share of income), the band to Wawasan, and the button to add an entry (the bottom bar's middle button is Ask).
// isLoading: the figures show as zeros and roll in once the month has loaded. isFrozen: the
// account is paused (D102), so the add button goes.
import { ArrowDownLeft, ArrowUpRight, Plus } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { CardFigure } from '@/lib/cardFigure'
import { incomeShareWords } from '@/lib/highlights'
import { moneyText } from '@/lib/money'
import StatTiles, { type StatTile } from '@/components/ui/StatTiles.vue'
import HomeFigure from './HomeFigure.vue'
import HomeHero from './HomeHero.vue'
import InsightNudge from './InsightNudge.vue'

// change: spending so far against the same days of last month, in percent; null when there's
// nothing to compare, which also hides the nudge.
const props = defineProps<{
  name: string | null
  monthName: string
  previousName: string
  spent: number
  earned: number
  currency: string
  change: number | null
  isLoading?: boolean
  isFrozen?: boolean
}>()
const figure = defineModel<CardFigure>('figure', { default: 'net' }) // the header's big number
const { t } = useI18n()
// None while loading: the zeros there aren't the month's yet.
const shares = computed(() =>
  props.isLoading ? { spent: null, outcome: null } : incomeShareWords(props.earned, props.spent, t),
)
const tiles = computed<StatTile[]>(() => [
  {
    key: 'income',
    label: t('common.income'),
    value: `+${moneyText(props.earned, props.currency, props.isLoading)}`,
    tone: 'pos',
    icon: ArrowDownLeft,
  },
  {
    key: 'spending',
    label: t('common.spending'),
    value: moneyText(props.spent, props.currency, props.isLoading),
    note: shares.value.spent ?? undefined,
    tone: 'neg',
    icon: ArrowUpRight,
  },
])
</script>

<template>
  <div class="flex flex-col">
    <HomeHero class="-mx-5 -mt-4" :name="name" overlapped>
      <HomeFigure
        v-model:figure="figure"
        :month-name="monthName"
        :previous-name="previousName"
        :spent="spent"
        :earned="earned"
        :currency="currency"
        :change="change"
        :shares="shares"
        :is-loading="isLoading"
      />
    </HomeHero>
    <StatTiles class="relative -mt-14" :tiles="tiles" :is-loading="isLoading" />
    <InsightNudge class="mt-4" :has-news="change !== null" />
    <RouterLink v-if="!isFrozen" to="/add" class="btn btn-plum mt-3 no-underline" data-test="phone-add">
      <Plus class="size-[18px]" aria-hidden="true" />{{ $t('home.addEntry') }}
    </RouterLink>
  </div>
</template>
