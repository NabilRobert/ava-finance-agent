<script setup lang="ts">
// The top of Home on a phone, personal view (board Main): the brand header with what's left
// this month, the income and spending tiles overlapping its bottom edge, and the nudge to
// Wawasan when this month has something to compare with last month.
import { ArrowDownLeft, ArrowUpRight } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import StatTiles, { type StatTile } from '@/components/StatTiles.vue'
import HomeHero from './HomeHero.vue'
import HomeLeftover from './HomeLeftover.vue'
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
}>()
const { t } = useI18n()
const tiles = computed<StatTile[]>(() => [
  {
    key: 'income',
    label: t('common.income'),
    value: `+${formatMoney(props.earned, props.currency)}`,
    tone: 'pos',
    icon: ArrowDownLeft,
  },
  {
    key: 'spending',
    label: t('common.spending'),
    value: formatMoney(props.spent, props.currency),
    tone: 'neg',
    icon: ArrowUpRight,
  },
])
</script>

<template>
  <!-- No page backing: the header, tiles and nudge carry their own colours, and the
       pattern shows round the header's rounded corners, as drawn. -->
  <div class="flex flex-col bg-transparent shadow-none">
    <HomeHero class="-mx-5 -mt-4 shadow-none" :name="name" overlapped>
      <HomeLeftover
        :month-name="monthName"
        :previous-name="previousName"
        :leftover="earned - spent"
        :currency="currency"
        :change="change"
      />
    </HomeHero>
    <StatTiles class="relative -mt-14" :tiles="tiles" />
    <InsightNudge v-if="change !== null" class="mt-4" />
  </div>
</template>
