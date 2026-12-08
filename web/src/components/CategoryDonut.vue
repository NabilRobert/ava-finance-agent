<script setup lang="ts">
// Money by category as a donut, with the total in its middle and a legend beside it.
// Clicking a category hides it, and the rest fill the circle; plain SVG, one circle per
// slice, each drawn as a dash of its share of the ring.
import { computed } from 'vue'
import { slicesOf, toggled } from '@/lib/categories'
import { formatCompact, formatMoney } from '@/lib/money'

const RADIUS = 15.915 // a circumference of 100, so a share is its dash length
const RING_WIDTH = 7
const VIEW_BOX = 42
// The circle's width in pixels, by size; the template's size-[...] classes match.
const CIRCLE_PX = { compact: 128, md: 150, lg: 200 } as const
// The hole's width as a share of the circle, and how much of it the text may use, so a
// long amount ("¥1,234,567") never runs over the ring on a phone.
const HOLE_SHARE = (2 * (RADIUS - RING_WIDTH / 2)) / VIEW_BOX
const TEXT_ROOM = 0.86
// A character's average width as a share of the font size: digits and "Rp" in semibold,
// and the label in regular. Generous, so the estimate errs towards fitting.
const AMOUNT_GLYPH = 0.62
const LABEL_GLYPH = 0.56
const MIN_FONT_PX = 9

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
const amount = computed(() => formatCompact(total.value, props.currency))
const circlePx = computed(() => CIRCLE_PX[props.compact ? 'compact' : (props.size ?? 'md')])

// The largest font up to `largest` at which `text` fits across the hole.
function fittedFont(text: string, glyph: number, largest: number): string {
  const room = circlePx.value * HOLE_SHARE * TEXT_ROOM
  const fits = Math.floor(room / (Math.max(text.length, 1) * glyph))
  return `${Math.max(MIN_FONT_PX, Math.min(largest, fits))}px`
}
</script>

<template>
  <div
    class="grid items-center gap-5"
    :class="
      bare
        ? ''
        : compact
          ? 'grid-cols-[128px_1fr]'
          : size === 'lg'
            ? 'sm:grid-cols-[200px_1fr]'
            : 'grid-cols-[150px_1fr]'
    "
  >
    <div class="relative" :class="compact ? 'size-[128px]' : size === 'lg' ? 'size-[200px]' : 'size-[150px]'">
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
      <div class="absolute inset-0 flex flex-col items-center justify-center leading-tight whitespace-nowrap">
        <span class="text-muted" :style="{ fontSize: fittedFont(centerLabel, LABEL_GLYPH, compact ? 12 : 13) }">{{
          centerLabel
        }}</span>
        <span class="font-semibold" :style="{ fontSize: fittedFont(amount, AMOUNT_GLYPH, compact ? 16 : 18) }">{{
          amount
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
          @click="hidden = toggled(hidden, slice.label)"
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
