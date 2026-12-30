<script setup lang="ts">
// Money by category as a donut (component sheet: CategoryDonut), with the total in its
// middle and a legend beside it. Each slice is a rounded dash of its share of the ring, a
// little shorter so the round ends don't touch; no track under them. Clicking a category
// hides it: its slice shrinks away, the rest widen to fill the circle and the middle rolls to
// the new total. It turns in and draws on arrival (chart-motion.css: .dn).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { slicesOf, toggled } from '@/lib/categories'
import { AMOUNT_GLYPH } from '@/lib/chart'
import { formatCompact, formatMoney } from '@/lib/money'
import { percentText, sharePercents } from '@/lib/shares'
import OdometerAmount from '../ui/OdometerAmount.vue'

const RADIUS = 15.915 // a circumference of 100, so a share is its dash length
const RING_WIDTH = 6.5
const SLICE_GAP = 3.25 // of the ring's 100: room for the two round ends between slices
const MIN_DASH = 0.01 // a tiny slice still shows as a dot
const VIEW_BOX = 42
// The circle's width in pixels, by size; the template's size-[...] classes match.
const CIRCLE_PX = { compact: 128, md: 150, lg: 200 } as const
// The hole's width as a share of the circle, and how much of it the text may use, so a
// long amount ("¥1,234,567") never runs over the ring on a phone.
const HOLE_SHARE = (2 * (RADIUS - RING_WIDTH / 2)) / VIEW_BOX
const TEXT_ROOM = 0.86
// The label's average character width as a share of the font size, in regular; the
// amount's, in semibold, is lib/chart.ts's AMOUNT_GLYPH. Generous, so both err towards fitting.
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
  tone?: 'neg' | 'pos' // the centre amount in the spending or income colour
  colors?: Record<string, string> // for labels that aren't categories
  centerAmount?: number // the middle's figure when it isn't the slices' sum (Keduanya: the net)
}>()
const { t } = useI18n()
const hidden = defineModel<Set<string>>('hidden', { default: () => new Set<string>() })
const slices = computed(() => slicesOf(props.totals, hidden.value, undefined, props.colors))
const all = computed(() => slicesOf(props.totals, undefined, undefined, props.colors))
const total = computed(() => slices.value.reduce((sum, slice) => sum + slice.total, 0))
const amount = computed(() => formatCompact(props.centerAmount ?? total.value, props.currency))
// Each shown slice's share as the legend reads it (lib/shares.ts): they make 100%, and a
// small one reads "<1%", never 0%. A hidden one has none.
function legendShare(label: string): string {
  const percent = legendPercents.value.get(label)
  return percent === undefined ? '—' : percentText(percent, t)
}
const legendPercents = computed(() => {
  const percents = sharePercents(slices.value.map((slice) => ({ value: slice.total, group: 'shown' }))).parts
  return new Map(slices.value.map((slice, index) => [slice.label, percents[index] ?? 0]))
})
// Every slice on the ring, hidden ones kept at no width, so hiding a category shrinks its
// slice in place and showing it grows it back, instead of the ring being redrawn.
const ring = computed(() => {
  const shown = new Map(slices.value.map((slice) => [slice.label, slice]))
  const labels = [...new Set([...all.value.map((slice) => slice.label), ...shown.keys()])]
  const colorOf = new Map([...all.value, ...slices.value].map((slice) => [slice.label, slice.color]))
  let startsAt = 0
  return labels.map((label) => {
    const share = shown.get(label)?.share ?? 0
    const slice = { label, share, startsAt, color: colorOf.get(label), isHidden: !shown.has(label) }
    startsAt += share
    return slice
  })
})

function dash(share: number): string {
  const length = Math.max(share * 100 - SLICE_GAP, MIN_DASH)
  return `${length} ${100 - length}`
}

// The usual size puts its legend under the circle in a card (the nearest @container) too narrow
// for both, by the card's width rather than the screen's: beside it, a computer's half-width
// column cut the names to "G…" next to a salary's long amount.
const isFittedToCard = computed(() => !props.compact && props.size !== 'lg')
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
    class="grid items-center gap-[18px]"
    :class="
      bare
        ? ''
        : compact
          ? 'grid-cols-[128px_1fr]'
          : size === 'lg'
            ? 'sm:grid-cols-[200px_1fr]'
            : '@md:grid-cols-[140px_1fr]'
    "
  >
    <div
      class="relative"
      :class="[
        isFittedToCard ? '@max-md:justify-self-center' : 'max-sm:justify-self-center',
        compact ? 'size-[128px]' : size === 'lg' ? 'size-[200px]' : 'size-[140px]',
      ]"
    >
      <svg viewBox="0 0 42 42" class="dn size-full" role="img" :aria-label="`${centerLabel} ${amount}`">
        <g transform="rotate(-90 21 21)" fill="none" :stroke-width="RING_WIDTH" stroke-linecap="round">
          <circle v-if="!slices.length" cx="21" cy="21" :r="RADIUS" stroke="var(--line)" stroke-dasharray="2 2" />
          <circle
            v-for="(slice, index) in ring"
            :key="slice.label"
            class="dn-seg"
            :style="{
              '--i': index + 1,
              strokeDasharray: dash(slice.share),
              strokeDashoffset: -(slice.startsAt * 100 + SLICE_GAP / 2),
              opacity: slice.isHidden ? 0 : 1,
            }"
            cx="21"
            cy="21"
            :r="RADIUS"
            :stroke="slice.color"
          />
        </g>
      </svg>
      <div class="dn-label absolute inset-0 flex flex-col items-center justify-center leading-tight whitespace-nowrap">
        <span class="text-muted" :style="{ fontSize: fittedFont(centerLabel, LABEL_GLYPH, 12) }">{{
          centerLabel
        }}</span>
        <OdometerAmount
          class="font-bold"
          :class="{ 'text-neg': tone === 'neg', 'text-pos': tone === 'pos' }"
          :style="{ fontSize: fittedFont(amount, AMOUNT_GLYPH, size === 'lg' ? 18 : 14) }"
          :text="amount"
          data-test="donut-amount"
        />
      </div>
    </div>
    <ul v-if="!bare" class="m-0 flex list-none flex-col gap-[5px] p-0">
      <li v-for="slice in all" :key="slice.label">
        <button
          type="button"
          class="-mx-1.5 grid w-[calc(100%+12px)] items-center gap-2 rounded-lg px-1.5 text-left transition-opacity duration-200 hover:bg-sunk"
          :class="[
            compact
              ? 'h-[26px] grid-cols-[10px_minmax(0,1fr)_32px] text-[13px]'
              : 'grid-cols-[10px_minmax(0,1fr)_auto_36px] py-1 text-sm',
            hidden.has(slice.label) ? 'line-through opacity-40' : '',
          ]"
          :title="$t('home.toggleHint')"
          :aria-pressed="!hidden.has(slice.label)"
          @click="hidden = toggled(hidden, slice.label)"
        >
          <span class="dn-swatch size-2.5 rounded-[3px]" :style="{ background: slice.color }" />
          <span class="truncate">{{ slice.label }}</span>
          <span v-if="!compact" class="font-semibold">{{ formatMoney(slice.total, currency) }}</span>
          <span class="text-right text-muted" data-test="slice-share">{{ legendShare(slice.label) }}</span>
        </button>
      </li>
    </ul>
  </div>
</template>
