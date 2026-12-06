<script setup lang="ts">
// Money by category as a donut, with the total in its middle and a legend beside it.
// Clicking a category hides it, and the rest fill the circle; plain SVG, one circle per
// slice, each drawn as a dash of its share of the ring.
import { computed } from 'vue'
import { slicesOf } from '@/lib/categories'
import { formatCompact, formatMoney } from '@/lib/money'

const RADIUS = 15.915 // a circumference of 100, so a share is its dash length
const RING_WIDTH = 7

// bare: the circle alone, for a page that lists the categories in its own table.
// compact: the phone's smaller circle, with a legend of names and shares only.
const props = defineProps<{
  totals: Map<string, number>
  centerLabel: string
  size?: 'md' | 'lg'
  bare?: boolean
  compact?: boolean
  currency?: string
}>()
const hidden = defineModel<Set<string>>('hidden', { default: () => new Set<string>() })
const slices = computed(() => slicesOf(props.totals, hidden.value))
const all = computed(() => slicesOf(props.totals))
const total = computed(() => slices.value.reduce((sum, slice) => sum + slice.total, 0))

function toggle(label: string): void {
  const next = new Set(hidden.value)
  if (next.has(label)) next.delete(label)
  else next.add(label)
  hidden.value = next
}
</script>

<template>
  <div
    class="grid items-center gap-5"
    :class="
      bare
        ? ''
        : compact
          ? 'grid-cols-[110px_1fr]'
          : size === 'lg'
            ? 'sm:grid-cols-[200px_1fr]'
            : 'grid-cols-[150px_1fr]'
    "
  >
    <div class="relative" :class="compact ? 'size-[110px]' : size === 'lg' ? 'size-[200px]' : 'size-[150px]'">
      <svg viewBox="0 0 42 42" class="size-full -rotate-90" role="img" :aria-label="centerLabel">
        <circle cx="21" cy="21" :r="RADIUS" fill="none" stroke="var(--sunk)" :stroke-width="RING_WIDTH" />
        <circle
          v-for="slice in slices"
          :key="slice.label"
          cx="21"
          cy="21"
          :r="RADIUS"
          fill="none"
          :stroke="slice.color"
          :stroke-width="RING_WIDTH"
          :stroke-dasharray="`${slice.share * 100} ${100 - slice.share * 100}`"
          :stroke-dashoffset="-slice.startsAt * 100"
          class="transition-all duration-300"
        />
      </svg>
      <div class="absolute inset-0 flex flex-col items-center justify-center">
        <span class="text-muted" :class="compact ? 'text-xs' : 'text-[13px]'">{{ centerLabel }}</span>
        <span class="font-semibold" :class="compact ? 'text-base' : 'text-lg'">{{
          formatCompact(total, currency)
        }}</span>
      </div>
    </div>
    <ul v-if="!bare" class="m-0 flex list-none flex-col p-0">
      <li v-for="slice in all" :key="slice.label">
        <button
          class="-mx-1.5 grid w-[calc(100%+12px)] items-center gap-2.5 rounded-xs px-1.5 text-left transition-opacity duration-200 hover:bg-sunk"
          :class="[
            compact
              ? 'h-[26px] grid-cols-[10px_minmax(0,1fr)_34px] text-sm'
              : 'grid-cols-[10px_minmax(0,1fr)_auto_34px] py-1 text-[15px]',
            hidden.has(slice.label) ? 'line-through opacity-40' : '',
          ]"
          :title="$t('home.toggleHint')"
          :aria-pressed="!hidden.has(slice.label)"
          @click="toggle(slice.label)"
        >
          <span class="size-2.5 rounded-xs" :style="{ background: slice.color }" />
          <span class="truncate">{{ slice.label }}</span>
          <span v-if="!compact">{{ formatMoney(slice.total, currency) }}</span>
          <span class="text-right text-muted">{{
            hidden.has(slice.label) ? '—' : `${Math.round((slice.total / Math.max(total, 1)) * 100)}%`
          }}</span>
        </button>
      </li>
    </ul>
  </div>
</template>
