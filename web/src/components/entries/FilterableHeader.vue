<script setup lang="ts">
// The Category, Receipt or Amount column's header in Catatan's tables (EntryTable,
// EntryCards): its filter when the page passes filters (a checklist, or AmountFilter's range
// and order), plain text otherwise (Ask's sources reuse the tables without them).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ColumnFilters, ColumnOptions } from '@/lib/columnFilters'
import ColumnFilter from '@/components/ColumnFilter.vue'
import AmountFilter from './AmountFilter.vue'

const NAME_KEYS = { categories: 'common.category', receipts: 'common.receipt', amount: 'common.amount' }

const props = defineProps<{ column: keyof typeof NAME_KEYS; options?: ColumnOptions }>()
const filters = defineModel<ColumnFilters>('filters')
const { t } = useI18n()
const name = computed(() => t(NAME_KEYS[props.column]))
</script>

<template>
  <ColumnFilter
    v-if="filters && options && column === 'categories'"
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
