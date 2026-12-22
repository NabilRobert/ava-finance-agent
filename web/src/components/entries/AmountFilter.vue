<script setup lang="ts">
// The Amount column's header in Catatan: the order (biggest or smallest first) and a
// range, From and To, in the currency shown on the Rp / ¥ switch, typed as the add form
// takes amounts ("50.000", or "1,200" for yen). An empty field is no bound. The header turns
// brand-coloured, its icon the chosen order, while either is set.
import { ArrowDownWideNarrow, ArrowUpNarrowWide, Check, ListFilter } from 'lucide-vue-next'
import { computed, reactive, watch, type Component } from 'vue'
import { useI18n } from 'vue-i18n'
import { AMOUNT_ORDERS, hasRange, type AmountRange, type RowOrder } from '@/lib/columnFilters'
import { amountForInput, amountFromInput, currencySymbol } from '@/lib/money'
import HeaderPopover from '@/components/ui/HeaderPopover.vue'

type Bound = keyof AmountRange

const ORDER_ICONS: Partial<Record<RowOrder, Component>> = { biggest: ArrowDownWideNarrow, smallest: ArrowUpNarrowWide }

const props = defineProps<{ column: string; currency: string }>()
const range = defineModel<AmountRange>('range', { required: true })
const order = defineModel<RowOrder>('order', { required: true })
const { t } = useI18n()
const label = computed(() => t('entries.filterBy', { column: props.column }))
const isOrdering = computed(() => AMOUNT_ORDERS.includes(order.value))
const isActive = computed(() => hasRange(range.value) || isOrdering.value)
// What's typed, kept while it's being typed ("50." on the way to "50.000").
const drafts = reactive<Partial<Record<Bound, string>>>({})

function parsed(text: string): number | null {
  return text.trim() ? amountFromInput(text, props.currency) : null
}

function textOf(bound: Bound): string {
  const value = range.value[bound]
  return drafts[bound] ?? (value === null ? '' : amountForInput(value, props.currency))
}

function type(bound: Bound, text: string): void {
  drafts[bound] = text
  range.value = { ...range.value, [bound]: parsed(text) }
}

function clear(): void {
  delete drafts.min
  delete drafts.max
  range.value = { min: null, max: null }
  if (isOrdering.value) order.value = 'newest'
}

// A range changed from outside (the page's "show every entry", the Rp / ¥ switch) drops a
// draft that no longer matches it.
watch([range, () => props.currency], () => {
  for (const bound of ['min', 'max'] as const) {
    const draft = drafts[bound]
    if (draft !== undefined && parsed(draft) !== range.value[bound]) delete drafts[bound]
  }
})
</script>

<template>
  <HeaderPopover :column="column" :label="label" :icon="ORDER_ICONS[order] ?? ListFilter" :is-active="isActive">
    <ul class="m-0 flex list-none flex-col p-0" role="listbox" :aria-label="$t('entries.order')">
      <li v-for="choice in AMOUNT_ORDERS" :key="choice">
        <button
          type="button"
          class="flex h-10 w-full items-center gap-2.5 rounded-xl px-2.5 text-left text-ink hover:bg-sunk"
          :class="order === choice ? 'bg-sunk font-semibold' : ''"
          role="option"
          :aria-selected="order === choice"
          @click="order = choice"
        >
          <component :is="ORDER_ICONS[choice]" class="size-4 text-muted" aria-hidden="true" />
          {{ $t(`entries.orders.${choice}`) }}
          <Check v-if="order === choice" class="ml-auto size-4 text-brand-ink" aria-hidden="true" />
        </button>
      </li>
    </ul>
    <div class="mt-1 grid grid-cols-2 gap-2 border-t border-line px-1 pt-2.5 pb-1">
      <label v-for="bound in ['min', 'max'] as const" :key="bound" class="flex min-w-0 flex-col gap-1">
        <span class="field-label">{{ $t(`entries.bounds.${bound}`) }}</span>
        <span class="relative flex items-center">
          <span class="pointer-events-none absolute left-2.5 text-sm text-muted">{{ currencySymbol(currency) }}</span>
          <input
            :value="textOf(bound)"
            class="field h-10 w-full min-w-0 pr-2 pl-8 text-sm tabular-nums focus:border-brand"
            inputmode="numeric"
            :aria-label="`${$t(`entries.bounds.${bound}`)} (${currencySymbol(currency)})`"
            :data-test="`amount-${bound}`"
            @input="type(bound, ($event.target as HTMLInputElement).value)"
          />
        </span>
      </label>
    </div>
    <button
      v-if="isActive"
      type="button"
      class="mt-1 h-10 rounded-xl border-t border-line px-2.5 text-left font-semibold text-brand-ink hover:bg-sunk"
      @click="clear"
    >
      {{ $t('entries.clearFilter') }}
    </button>
  </HeaderPopover>
</template>
