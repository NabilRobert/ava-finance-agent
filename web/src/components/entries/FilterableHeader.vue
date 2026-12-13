<script setup lang="ts">
// The Category or Receipt column's header in Catatan's tables (EntryTable, EntryCards): a
// column filter when the page passes filters, plain text otherwise (Ask's sources reuse
// the tables without them).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ColumnFilters, ColumnOptions } from '@/lib/columnFilters'
import ColumnFilter from '@/components/ColumnFilter.vue'

const props = defineProps<{ column: keyof ColumnFilters; options?: ColumnOptions }>()
const filters = defineModel<ColumnFilters>('filters')
const { t } = useI18n()
const name = computed(() => (props.column === 'categories' ? t('common.category') : t('common.receipt')))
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
