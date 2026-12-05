<script setup lang="ts">
// Spending by category as a donut and a legend: plain SVG, one circle per slice,
// each drawn as a dash of its share of the ring.
import { computed } from 'vue'
import { spendingSlices } from '@/lib/categories'
import { formatMoney } from '@/lib/money'
import type { Entry } from '@/lib/types'

const RADIUS = 15.915 // a circumference of 100, so a share is its dash length
const RING_WIDTH = 6

const props = defineProps<{ entries: Entry[] }>()
const slices = computed(() => spendingSlices(props.entries))
</script>

<template>
  <div v-if="slices.length" class="flex flex-col items-center gap-5 sm:flex-row">
    <svg viewBox="0 0 42 42" class="size-40 shrink-0 -rotate-90" role="img" aria-label="Spending by category">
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
      />
    </svg>
    <ul class="w-full space-y-2 text-sm">
      <li v-for="slice in slices" :key="slice.label" class="flex items-center gap-2">
        <span class="size-3 shrink-0 rounded-full" :style="{ background: slice.color }" />
        <span class="flex-1">{{ slice.label }}</span>
        <span class="text-muted tabular-nums">{{ Math.round(slice.share * 100) }}%</span>
        <span class="w-28 text-right font-medium tabular-nums">{{ formatMoney(slice.total, 'IDR') }}</span>
      </li>
    </ul>
  </div>
  <p v-else class="py-6 text-center text-muted">No spending this month yet.</p>
</template>
