<script setup lang="ts">
// Where the money in focus went: the category chips, the circle and the table with each
// category's share and its change against the span compared with. Clicking a chip, slice
// or row hides that category (`hidden`, shared with the page so Reset can clear it).
import { computed } from 'vue'
import { categoryTotals, INCOME_CATEGORIES, SPENDING_CATEGORIES } from '@/lib/categories'
import type { CategoryTotal, Entry } from '@/lib/types'
import CategoryDonut from '@/components/CategoryDonut.vue'
import CategoryChips from '@/components/insights/CategoryChips.vue'
import CategoryTable from '@/components/insights/CategoryTable.vue'

const props = defineProps<{
  categories: CategoryTotal[]
  beforeCategories: CategoryTotal[]
  direction: Entry['direction']
  currency: string
  focusName: string // "Desember 2026", in the circle on a wide screen
  focusShort: string // "Des", in the phone's smaller circle
  compareLabel: string
  isBusy: boolean
}>()
const hidden = defineModel<Set<string>>('hidden', { required: true })

const chipCategories = computed(() => (props.direction === 'income' ? INCOME_CATEGORIES : SPENDING_CATEGORIES))
const totals = computed(() => categoryTotals(props.categories, props.direction, props.currency))
const previous = computed(() => categoryTotals(props.beforeCategories, props.direction, props.currency))
</script>

<template>
  <CategoryChips v-model:hidden="hidden" class="max-md:hidden" :categories="chipCategories" />
  <section
    :aria-busy="isBusy"
    :class="isBusy ? 'refreshing' : ''"
    class="grid items-start gap-6 pt-1.5 max-md:grid-cols-[110px_minmax(0,1fr)] max-md:items-center md:grid-cols-[200px_minmax(0,1fr)] md:gap-9"
  >
    <CategoryDonut
      :tone="direction === 'income' ? 'pos' : 'neg'"
      v-model:hidden="hidden"
      class="justify-self-center max-md:hidden"
      :totals="totals"
      :center-label="focusName"
      :currency="currency"
      size="lg"
      bare
    />
    <CategoryDonut
      :tone="direction === 'income' ? 'pos' : 'neg'"
      v-model:hidden="hidden"
      class="md:hidden"
      :totals="totals"
      :center-label="focusShort"
      :currency="currency"
      compact
      bare
    />
    <CategoryTable
      v-model:hidden="hidden"
      :totals="totals"
      :previous="previous"
      :period-name="focusName"
      :compare-label="compareLabel"
      :direction="direction"
      :currency="currency"
    />
  </section>
</template>
