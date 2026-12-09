<script setup lang="ts">
// Where the money in focus went: the category chips, the circle and the table with each
// category's share and its change against the span compared with. Clicking a chip, slice
// or row hides that category (`hidden`, shared with the page so Reset can clear it). With
// "Keduanya" (board DesktopWawasan) the circle and table set income against spending, and
// the circle's middle is what's left: income less spending, of the kinds shown.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { categoryTotals, INCOME_CATEGORIES, SPENDING_CATEGORIES } from '@/lib/categories'
import type { CategoryTotal, Entry } from '@/lib/types'
import CategoryDonut from '@/components/CategoryDonut.vue'
import CategoryChips from '@/components/insights/CategoryChips.vue'
import CategoryTable from '@/components/insights/CategoryTable.vue'
import type { Kind } from '@/components/insights/SpanChart.vue'

const props = defineProps<{
  categories: CategoryTotal[]
  beforeCategories: CategoryTotal[]
  direction: Entry['direction']
  kind: Kind
  currency: string
  focusName: string // "Desember 2026", in the circle on a wide screen
  focusShort: string // "Des", in the phone's smaller circle
  compareLabel: string
  isBusy: boolean
}>()
const hidden = defineModel<Set<string>>('hidden', { required: true })

const { t } = useI18n()
const isBoth = computed(() => props.kind === 'both')
const chipCategories = computed(() => (props.direction === 'income' ? INCOME_CATEGORIES : SPENDING_CATEGORIES))

// One slice per kind: everything that came in against everything that went out.
function byKind(categories: CategoryTotal[]): Map<string, number> {
  const sum = (direction: Entry['direction']): number =>
    [...categoryTotals(categories, direction, props.currency).values()].reduce((total, each) => total + each, 0)
  return new Map([
    [t('common.income'), sum('income')],
    [t('common.spending'), sum('spending')],
  ])
}

const totals = computed(() =>
  isBoth.value ? byKind(props.categories) : categoryTotals(props.categories, props.direction, props.currency),
)
const previous = computed(() =>
  isBoth.value
    ? byKind(props.beforeCategories)
    : categoryTotals(props.beforeCategories, props.direction, props.currency),
)
const kindDirections = computed((): Record<string, Entry['direction']> =>
  isBoth.value ? { [t('common.income')]: 'income', [t('common.spending')]: 'spending' } : {},
)
// Keduanya's middle: what came in less what went out, leaving out a kind that's hidden.
const net = computed(() => {
  const shown = (label: string): number => (hidden.value.has(label) ? 0 : (totals.value.get(label) ?? 0))
  return shown(t('common.income')) - shown(t('common.spending'))
})
// The middle's colour: spending's or income's for one kind; for Keduanya, ink, or
// spending's colour when more went out than came in.
const centerTone = computed(() => {
  if (isBoth.value) return net.value < 0 ? 'neg' : undefined
  return props.direction === 'income' ? 'pos' : 'neg'
})
const kindColors = computed(() =>
  isBoth.value ? { [t('common.income')]: 'var(--color-teal)', [t('common.spending')]: 'var(--color-plum)' } : {},
)
</script>

<template>
  <CategoryChips v-if="!isBoth" v-model:hidden="hidden" class="max-md:hidden" :categories="chipCategories" />
  <section
    :aria-busy="isBusy"
    :class="isBusy ? 'refreshing' : ''"
    class="grid items-start gap-6 pt-1.5 max-md:grid-cols-[110px_minmax(0,1fr)] max-md:items-center md:grid-cols-[200px_minmax(0,1fr)] md:gap-9"
  >
    <CategoryDonut
      v-model:hidden="hidden"
      :tone="centerTone"
      :center-amount="isBoth ? net : undefined"
      class="justify-self-center max-md:hidden"
      :totals="totals"
      :center-label="focusName"
      :currency="currency"
      :colors="kindColors"
      size="lg"
      bare
    />
    <CategoryDonut
      v-model:hidden="hidden"
      :tone="centerTone"
      :center-amount="isBoth ? net : undefined"
      class="md:hidden"
      :totals="totals"
      :center-label="focusShort"
      :currency="currency"
      :colors="kindColors"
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
      :colors="kindColors"
      :directions="kindDirections"
    />
  </section>
</template>
