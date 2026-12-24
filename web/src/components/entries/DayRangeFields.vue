<script setup lang="ts">
// A span of days as two date fields, From and To: Catatan's date column (DateFilter) and the
// Logs page's filters (D101). A To before From moves the other end with it. A cleared field
// keeps the span as it was, unless the span may be open-ended, where '' leaves that end
// open (from the first day, or up to today).
import type { DayRange } from '@/lib/dateRange'

type Bound = keyof DayRange

const BOUNDS: readonly Bound[] = ['from', 'to']
const BOUND_KEYS: Record<Bound, string> = { from: 'entries.bounds.min', to: 'entries.bounds.max' }

const props = defineProps<{ isOpenEnded?: boolean }>()
const range = defineModel<DayRange>({ required: true })

function pick(bound: Bound, day: string): void {
  if (!day && !props.isOpenEnded) return
  const other: Bound = bound === 'from' ? 'to' : 'from'
  const otherDay = range.value[other]
  const isCrossed = day !== '' && otherDay !== '' && (bound === 'from' ? day > otherDay : day < otherDay)
  range.value = { ...range.value, [bound]: day, ...(isCrossed ? { [other]: day } : {}) }
}
</script>

<template>
  <div class="flex gap-2">
    <label v-for="bound in BOUNDS" :key="bound" class="flex min-w-0 flex-1 flex-col gap-1">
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
</template>
