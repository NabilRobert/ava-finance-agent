<script setup lang="ts">
// Home's circle: the period's money by category, spending or income, picked on the switch in
// its heading (Keluar first). The heading, slices, legend and middle all follow the choice,
// which is the circle's own: the big number's switch (FigureSwitch.vue) doesn't move it.
// What's hidden in the legend is kept apart for each choice, so hiding Lainnya in Keluar
// leaves Masuk's Lainnya showing. A choice with nothing in it says so in place of the circle.
// entries: null while the period first loads. isRefreshing: another period is on its way.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { totalsByCategory } from '@/lib/categories'
import { currencySymbol } from '@/lib/money'
import type { Option } from '@/lib/options'
import type { Entry } from '@/lib/types'
import CategoryDonut from '@/components/categories/CategoryDonut.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SectionHead from '@/components/ui/SectionHead.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'

type Direction = Entry['direction']

const props = defineProps<{ entries: Entry[] | null; currency: string; isRefreshing?: boolean }>()
const { t } = useI18n()
const direction = ref<Direction>('spending')
const hiddenIn = ref<Record<Direction, Set<string>>>({ spending: new Set(), income: new Set() })

const options = computed<Option<Direction>[]>(() => [
  { value: 'spending', label: t('common.out') },
  { value: 'income', label: t('common.in') },
])
const isIncome = computed(() => direction.value === 'income')
const totals = computed(() => totalsByCategory(props.entries ?? [], direction.value, props.currency))
const hidden = computed({
  get: () => hiddenIn.value[direction.value],
  set: (labels) => (hiddenIn.value[direction.value] = labels),
})
const centerLabel = computed(() => {
  if (hidden.value.size) return t('home.selected')
  return t(isIncome.value ? 'common.in' : 'common.out')
})
// Nothing in the shown currency; some in the other one is said, or the line would be wrong.
const emptyText = computed(() => {
  const isInOtherCurrency = props.entries?.some((entry) => entry.direction === direction.value)
  if (!isInOtherCurrency) return t(`home.noneOf.${direction.value}`)
  return t(`home.noneInCurrency.${direction.value}`, { currency: currencySymbol(props.currency) })
})
</script>

<template>
  <section class="card @container flex flex-col gap-4 px-6 py-[22px]" data-test="home-categories">
    <!-- On a narrow phone with larger text the switch goes under the heading. -->
    <SectionHead class="flex-wrap" :title="$t(isIncome ? 'home.whereFrom' : 'home.whereMoney')">
      <SegmentedControl v-model="direction" :options="options" :label="$t('entries.direction')" dense />
    </SectionHead>
    <LoadingBlock v-if="!entries" kind="donut" />
    <p v-else-if="!totals.size" class="m-0 text-[15px] text-muted" data-test="categories-empty">{{ emptyText }}</p>
    <CategoryDonut
      v-else
      :key="direction"
      v-model:hidden="hidden"
      :tone="isIncome ? 'pos' : 'neg'"
      :class="{ refreshing: isRefreshing }"
      :totals="totals"
      :center-label="centerLabel"
      :currency="currency"
    />
    <!-- Under the circle: in the heading it would push the legend from under the finger. -->
    <button
      v-if="entries && totals.size && hidden.size"
      class="self-end text-sm font-semibold text-plum-ink"
      data-test="categories-show-all"
      @click="hidden = new Set()"
    >
      {{ $t('home.showAll') }}
    </button>
  </section>
</template>
