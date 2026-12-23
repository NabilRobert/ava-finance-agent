<script setup lang="ts">
// "Laju bulan ini" (board Desktop): spending added up day by day, this month as a dashed line
// in the accent colour with its area, up to today, against last month's whole month as a dotted
// line in the quiet colour; the totals at their ends, a millions axis on the left, days below.
// A line hidden from HomePace's legend fades out; the axis stays put, so the other line
// doesn't jump (an SVG path can't animate a rescale). `compact` is a phone's shape: about as
// wide as the screen in pixels, so its text stays readable, with fewer day labels.
// Any size of total fits: the axis always reaches the highest day (lib/chart.ts axisStep),
// the left margin widens to the longest axis label, and today's total turns to the left of
// its dot when it would run past the right edge; when it would then sit on last month's total,
// the lower of the two goes under its point (lib/chart.ts apartBaselines). Both totals are
// drawn last, with a halo in the card's colour, so a line passing behind never covers them.
// The days below span the longer of the two months, so a longer last month stays inside too,
// and a fixed day label that would touch today's is left out.
import { computed } from 'vue'
import { apartBaselines, axisStep, textWidth, type PointLabel } from '@/lib/chart'
import { currencySymbol, formatCompact, formatMoney } from '@/lib/money'

const WIDTH = 1000
const COMPACT_WIDTH = 360
const HEIGHT = 190
const LEFT = 44 // the least room for the axis labels; longer labels get more
const AXIS_GAP = 8 // between an axis label and the plot
const TOTAL_GAP = 10 // between today's dot and its total
const NOW_RISE = 8 // today's total sits this far over its dot
const LAST_RISE = 10 // last month's total, over its line's end
const LAST_INSET = 4 // last month's total, in from the right edge
// A ring of the card's colour round a total's letters, drawn under them.
const HALO = { 'paint-order': 'stroke', stroke: 'var(--card)', 'stroke-width': 3, 'stroke-linejoin': 'round' } as const
const RIGHT = 8
const TOP = 8
const BOTTOM = 166 // the baseline; the day labels sit under it
const DAY_TICKS = [1, 5, 15, 20, 25, 30]
const COMPACT_DAY_TICKS = [1, 10, 20, 30]
const GRID_LINES = 4
const DAY_GAP = 4 // the least room between two day labels

// thisMonth: totals so far, one per day up to today; lastMonth: totals for every day of it.
const props = defineProps<{
  thisMonth: number[]
  lastMonth: number[]
  daysInMonth: number
  currency: string
  label: string
  isThisMonthHidden?: boolean
  isLastMonthHidden?: boolean
  compact?: boolean
}>()

const width = computed(() => (props.compact ? COMPACT_WIDTH : WIDTH))
const axisFont = computed(() => (props.compact ? 13 : 11))
const totalFont = computed(() => (props.compact ? 14 : 12))

const top = computed(() => Math.max(1, ...props.thisMonth, ...props.lastMonth))
const step = computed(() => axisStep(top.value, GRID_LINES))
const scaleTop = computed(() => step.value * (GRID_LINES - 1) * 1.08)
const grid = computed(() => Array.from({ length: GRID_LINES }, (_, index) => index * step.value))
// The axis in short figures without the symbol ("5 jt", "1,2 M"); yen stays in full.
const axisLabels = computed(() =>
  grid.value.map((value) =>
    value ? formatCompact(value, props.currency).replace(currencySymbol(props.currency), '') : '0',
  ),
)
const left = computed(() =>
  Math.max(LEFT, ...axisLabels.value.map((label) => textWidth(label, axisFont.value) + AXIS_GAP)),
)
// The days across cover the longer of the two months, so after a 31-day month February's line
// ends short of the right edge: day 15 sits at one x for both lines, and last month is drawn
// whole, its total at its true end. Squeezing last month into this month's days would move
// its days; cutting it off would hide its last days and its real total.
const axisDays = computed(() => Math.max(props.daysInMonth, props.lastMonth.length))
const x = (day: number): number =>
  left.value + ((day - 1) / Math.max(1, axisDays.value - 1)) * (width.value - left.value - RIGHT)
const y = (value: number): number => BOTTOM - (value / scaleTop.value) * (BOTTOM - TOP)
const path = (values: number[]): string =>
  values.map((value, index) => `${x(index + 1).toFixed(1)},${y(value).toFixed(1)}`).join(' L')
const today = computed(() => props.thisMonth.length)
const nowValue = computed(() => props.thisMonth.at(-1) ?? 0)
const lastTotal = computed(() => props.lastMonth.at(-1) ?? 0)
const nowText = computed(() => formatMoney(nowValue.value, props.currency))
const isNowTextLeft = computed(
  () => x(today.value) + TOTAL_GAP + textWidth(nowText.value, totalFont.value) > width.value - RIGHT,
)
// Both totals' boxes, and their baselines once moved apart if they would overlap.
const nowLabel = computed<PointLabel>(() => {
  const dotX = x(today.value)
  const textLength = textWidth(nowText.value, totalFont.value)
  const left = isNowTextLeft.value ? dotX - TOTAL_GAP - textLength : dotX + TOTAL_GAP
  const pointY = y(nowValue.value)
  return { left, right: left + textLength, baseline: pointY - NOW_RISE, pointY }
})
const lastText = computed(() => formatMoney(lastTotal.value, props.currency))
const lastLabel = computed<PointLabel>(() => {
  const right = width.value - RIGHT - LAST_INSET
  const pointY = y(lastTotal.value)
  return { left: right - textWidth(lastText.value, totalFont.value), right, baseline: pointY - LAST_RISE, pointY }
})
const baselines = computed(() => {
  if (!props.lastMonth.length || !props.thisMonth.length) return [nowLabel.value.baseline, lastLabel.value.baseline]
  return apartBaselines(nowLabel.value, lastLabel.value, totalFont.value, BOTTOM)
})
// A fixed day label is left out where it would touch today's, which always shows: on a phone
// a day is about 10 wide, so the 9th's label ran into the 10th's. The wide chart has room.
const isClearOfToday = (day: number): boolean => {
  const room = (textWidth(String(day), axisFont.value) + textWidth(String(today.value), axisFont.value)) / 2
  return Math.abs(x(day) - x(today.value)) >= room + DAY_GAP
}
const ticks = computed(() =>
  [
    ...new Set([
      ...(props.compact ? COMPACT_DAY_TICKS : DAY_TICKS).filter((day) => day <= axisDays.value && isClearOfToday(day)),
      today.value,
    ]),
  ].sort((a, b) => a - b),
)
</script>

<template>
  <svg class="cs-reveal w-full" :viewBox="`0 0 ${width} ${HEIGHT}`" role="img" :aria-label="label">
    <g v-for="(value, index) in grid" :key="value" data-test="pace-axis">
      <line :x1="left" :x2="width - RIGHT" :y1="y(value)" :y2="y(value)" stroke="var(--line)" />
      <text :x="left - AXIS_GAP" :y="y(value) + 4" text-anchor="end" :font-size="axisFont" fill="var(--muted)">
        {{ axisLabels[index] }}
      </text>
    </g>
    <text
      v-for="day in ticks"
      :key="day"
      :x="x(day)"
      y="184"
      text-anchor="middle"
      :font-size="axisFont"
      fill="var(--muted)"
      data-test="pace-day"
    >
      {{ day }}
    </text>
    <line :x1="x(today)" :x2="x(today)" :y1="TOP" :y2="BOTTOM" stroke="var(--line)" stroke-dasharray="3 3" />
    <g v-if="lastMonth.length" class="cs-line" :class="{ 'opacity-0': isLastMonthHidden }" data-test="pace-last">
      <path
        :d="`M${path(lastMonth)}`"
        fill="none"
        stroke="var(--other)"
        stroke-width="3"
        stroke-dasharray="1 7"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </g>
    <g v-if="thisMonth.length" class="cs-line" :class="{ 'opacity-0': isThisMonthHidden }" data-test="pace-this">
      <path
        class="cs-area"
        :d="`M${path(thisMonth)} L${x(today)},${BOTTOM} L${left},${BOTTOM} Z`"
        fill="var(--pace-line)"
        fill-opacity="0.1"
      />
      <path
        :d="`M${path(thisMonth)}`"
        fill="none"
        stroke="var(--pace-line)"
        stroke-width="3.5"
        stroke-dasharray="10 8"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
      <circle :cx="x(today)" :cy="y(nowValue)" r="5" fill="var(--pace-line)" stroke="var(--card)" stroke-width="2.5" />
      <text
        :x="isNowTextLeft ? x(today) - TOTAL_GAP : x(today) + TOTAL_GAP"
        :y="baselines[0]"
        :text-anchor="isNowTextLeft ? 'end' : 'start'"
        :font-size="totalFont"
        font-weight="700"
        fill="var(--neg)"
        v-bind="HALO"
        data-test="pace-now"
      >
        {{ nowText }}
      </text>
    </g>
    <g v-if="lastMonth.length" class="cs-line" :class="{ 'opacity-0': isLastMonthHidden }">
      <text
        :x="lastLabel.right"
        :y="baselines[1]"
        text-anchor="end"
        :font-size="totalFont"
        font-weight="700"
        fill="var(--neg)"
        v-bind="HALO"
        data-test="pace-last-total"
      >
        {{ lastText }}
      </text>
    </g>
  </svg>
</template>
