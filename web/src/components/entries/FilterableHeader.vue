<script setup lang="ts">
// A column's header in Catatan's tables (EntryTable, EntryCards): its control when the page
// passes filters (Date's span and order, Amount's range and order, or a checklist), plain
// text otherwise (Ask's sources reuse the tables without them). `title` replaces the
// column's usual name (the phone's short "Tgl").
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ColumnFilters, ColumnOptions } from '@/lib/columnFilters'
import type { DayRange } from '@/lib/dateRange'
import ColumnFilter from '@/components/ui/ColumnFilter.vue'
import AmountFilter from './AmountFilter.vue'
import DateFilter from './DateFilter.vue'

const NAME_KEYS = {
  date: 'common.date',
  categories: 'common.category',
  receipts: 'common.receipt',
  amount: 'common.amount',
}

const props = defineProps<{ column: keyof typeof NAME_KEYS; options?: ColumnOptions; title?: string }>()
const filters = defineModel<ColumnFilters>('filters')
const range = defineModel<DayRange>('range') // the page's span, for the Date column
const { t } = useI18n()
const name = computed(() => props.title ?? t(NAME_KEYS[props.column]))
</script>

<template>
  <DateFilter
    v-if="filters && range && column === 'date'"
    v-model:range="range"
    :order="filters.order"
    :column="name"
    @update:order="filters = { ...filters, order: $event }"
  />
  <ColumnFilter
    v-else-if="filters && options && column === 'categories'"
    :model-value="filters.categories"
    :column="name"
    :label="$t('entries.filterBy', { column: name })"
    :options="options.categories"
    :clear-label="$t('entries.clearFilter')"
    @update:model-value="filters = { ...filters, categories: $event }"
  />
  <AmountFilter
    v-else-if="filters && options && column === 'amount'"
    :range="filters.amount"
    :order="filters.order"
    :column="name"
    :currency="options.currency"
    @update:range="filters = { ...filters, amount: $event }"
    @update:order="filters = { ...filters, order: $event }"
  />
  <ColumnFilter
    v-else-if="filters && options"
    :model-value="filters.receipts"
    :column="name"
    :label="$t('entries.filterBy', { column: name })"
    :options="options.receipts"
    :clear-label="$t('entries.clearFilter')"
    @update:model-value="filters = { ...filters, receipts: $event }"
  />
  <template v-else>{{ name }}</template>
</template>
