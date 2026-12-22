<script setup lang="ts">
// The Date column's header in Catatan: the order (newest or oldest first) and the span, From
// and To. The span is the page's own, the one the range button in the toolbar sets, so
// changing it here loads that span from Yosan: unlike the other columns it isn't limited
// to the rows already loaded. A To before From moves the other end with it.
import { ArrowDownNarrowWide, ArrowUpNarrowWide, Check } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { DATE_ORDERS, type RowOrder } from '@/lib/columnFilters'
import type { DayRange } from '@/lib/dateRange'
import HeaderPopover from '@/components/ui/HeaderPopover.vue'

type Bound = keyof DayRange

const ORDER_ICONS: Partial<Record<RowOrder, typeof ArrowDownNarrowWide>> = {
  newest: ArrowDownNarrowWide,
  oldest: ArrowUpNarrowWide,
}
const BOUNDS: readonly Bound[] = ['from', 'to']
const BOUND_KEYS: Record<Bound, string> = { from: 'entries.bounds.min', to: 'entries.bounds.max' }

const props = defineProps<{ column: string }>()
const range = defineModel<DayRange>('range', { required: true })
const order = defineModel<RowOrder>('order', { required: true })
const { t } = useI18n()
const label = computed(() => t('entries.filterBy', { column: props.column }))

function pick(bound: Bound, day: string): void {
  if (!day) return // a cleared date field: keep the span as it was
  const other: Bound = bound === 'from' ? 'to' : 'from'
  const isCrossed = bound === 'from' ? day > range.value.to : day < range.value.from
  range.value = { ...range.value, [bound]: day, ...(isCrossed ? { [other]: day } : {}) }
}
</script>

<template>
  <HeaderPopover
    :column="column"
    :label="label"
    :icon="ORDER_ICONS[order] ?? ArrowDownNarrowWide"
    :is-active="order === 'oldest'"
  >
    <ul class="m-0 flex list-none flex-col p-0" role="listbox" :aria-label="$t('entries.order')">
      <li v-for="choice in DATE_ORDERS" :key="choice">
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
    <div class="mt-1 flex flex-col gap-2 border-t border-line px-1 pt-2.5 pb-1">
      <label v-for="bound in BOUNDS" :key="bound" class="flex flex-col gap-1">
        <span class="field-label">{{ $t(BOUND_KEYS[bound]) }}</span>
        <input
          type="date"
          :value="range[bound]"
          class="field h-10 w-full text-sm focus:border-brand"
          :aria-label="$t(BOUND_KEYS[bound])"
          :data-test="`date-${bound}`"
          @change="pick(bound, ($event.target as HTMLInputElement).value)"
        />
      </label>
    </div>
  </HeaderPopover>
</template>
