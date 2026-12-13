<script setup lang="ts">
// "Laju bulan ini" (board Desktop): spending added up day by day, this month as a dashed line
// in the accent colour with its area, up to today, against last month's whole month as a dotted
// line in the quiet colour; the totals at their ends, a millions axis on the left, days below.
// A line hidden from HomePace's legend fades out; the axis stays put, so the other line
// doesn't jump (an SVG path can't animate a rescale). `compact` is a phone's shape: about as
// wide as the screen in pixels, so its text stays readable, with fewer day labels.
import { computed } from 'vue'
import { formatCompact, formatMoney } from '@/lib/money'

const WIDTH = 1000
const COMPACT_WIDTH = 360
const HEIGHT = 190
const LEFT = 44 // room for the axis labels
const RIGHT = 8
const TOP = 8
const BOTTOM = 166 // the baseline; the day labels sit under it
const DAY_TICKS = [1, 5, 15, 20, 25, 30]
const COMPACT_DAY_TICKS = [1, 10, 20, 30]
const GRID_LINES = 4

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
const step = computed(() => niceStep(top.value / (GRID_LINES - 1)))
const scaleTop = computed(() => step.value * (GRID_LINES - 1) * 1.08)
const x = (day: number): number =>
  LEFT + ((day - 1) / Math.max(1, props.daysInMonth - 1)) * (width.value - LEFT - RIGHT)
const y = (value: number): number => BOTTOM - (value / scaleTop.value) * (BOTTOM - TOP)
const path = (values: number[]): string =>
  values.map((value, index) => `${x(index + 1).toFixed(1)},${y(value).toFixed(1)}`).join(' L')
const today = computed(() => props.thisMonth.length)
const nowValue = computed(() => props.thisMonth.at(-1) ?? 0)
const lastTotal = computed(() => props.lastMonth.at(-1) ?? 0)
const grid = computed(() => Array.from({ length: GRID_LINES }, (_, index) => index * step.value))
const ticks = computed(() =>
  [
    ...new Set([
      ...(props.compact ? COMPACT_DAY_TICKS : DAY_TICKS).filter((day) => day <= props.daysInMonth),
      today.value,
    ]),
  ].sort((a, b) => a - b),
)

// A round step for the axis: 1, 2 or 5 times a power of ten.
function niceStep(raw: number): number {
  const power = 10 ** Math.floor(Math.log10(Math.max(raw, 1)))
  const scaled = raw / power
  return (scaled <= 1 ? 1 : scaled <= 2 ? 2 : 5) * power
}
</script>

<template>
  <svg class="cs-reveal w-full" :viewBox="`0 0 ${width} ${HEIGHT}`" role="img" :aria-label="label">
    <g v-for="value in grid" :key="value">
      <line :x1="LEFT" :x2="width - RIGHT" :y1="y(value)" :y2="y(value)" stroke="var(--line)" />
      <text :x="LEFT - 8" :y="y(value) + 4" text-anchor="end" :font-size="axisFont" fill="var(--muted)">
        {{ value ? formatCompact(value, currency).replace(/^Rp|^¥/, '') : '0' }}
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
      <text
        :x="width - RIGHT - 4"
        :y="y(lastTotal) - 10"
        text-anchor="end"
        :font-size="totalFont"
        font-weight="700"
        fill="var(--neg)"
      >
        {{ formatMoney(lastTotal, currency) }}
      </text>
    </g>
    <g v-if="thisMonth.length" class="cs-line" :class="{ 'opacity-0': isThisMonthHidden }" data-test="pace-this">
      <path
        class="cs-area"
        :d="`M${path(thisMonth)} L${x(today)},${BOTTOM} L${LEFT},${BOTTOM} Z`"
        fill="var(--color-plum)"
        fill-opacity="0.1"
      />
      <path
        :d="`M${path(thisMonth)}`"
        fill="none"
        stroke="var(--color-plum)"
        stroke-width="3.5"
        stroke-dasharray="10 8"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
      <circle :cx="x(today)" :cy="y(nowValue)" r="5" fill="var(--color-plum)" stroke="var(--card)" stroke-width="2.5" />
      <text :x="x(today) + 10" :y="y(nowValue) - 8" :font-size="totalFont" font-weight="700" fill="var(--neg)">
        {{ formatMoney(nowValue, currency) }}
      </text>
    </g>
  </svg>
</template>
