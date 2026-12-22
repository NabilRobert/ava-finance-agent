<script setup lang="ts">
// Periods as bars, the design's way: teal bars with one period accented (this month, or
// the one picked) in a stronger colour and an ink label. A period is a day, a month or a
// year (`grain`), labelled in the person's language. One or two series side by side, and,
// when `selected` is bound, a period the person can pick.
// compact: the phone's version, shorter, single-letter months and no values. With many
// bars (a month of days) only every few are labelled, so the labels never overlap.
// labels and titles: names for bars that aren't dates, such as weekdays, shown under the
// bars and read out by screen readers. As a line, the first series is dashed with its area
// and dots, any others dotted. A series hidden from the legend (isHidden) sinks away and
// the rest rescale to fill the height (chart-motion.css). `fitted` spans the line over its
// own values' range instead of from zero, and `solid` draws it unbroken: net worth over the
// months (board Aset), which moves far from zero and little against its size.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { periodLabel, periodTitle, type Grain } from '@/lib/dateRange'
import { formatCompact } from '@/lib/money'
import type { Lang } from '@/lib/preferences'

const HEADROOM = 1.08 // the tallest bar stops short of the top, so its value fits above
const MOST_LABELS = 12 // more and they'd touch on a phone
const FITTED_LOW = 10 // a fitted line keeps to the middle 80% of the height, as the board draws it
const FITTED_SPAN = 80

export interface BarSeries {
  values: number[]
  color: string // every period
  accent: string // the accented period
  lineColor?: string // the line's colour when drawn as a line (defaults to `color`)
  isHidden?: boolean // switched off in the chart's legend
}

const props = defineProps<{
  periods: string[] // "2026-12-08", "2026-12" or "2026", as the grain writes them
  grain?: Grain
  series: BarSeries[]
  accent?: string // the period to accent when none is picked
  showValues?: boolean
  tall?: boolean
  compact?: boolean
  currency?: string
  labels?: string[]
  titles?: string[]
  valueTone?: 'neg' | 'pos' // the picked bar's value label: spending or income colour
  shape?: 'bars' | 'line' // the line: the first series as a dashed line with dots (TrendChart)
  fitted?: boolean
  solid?: boolean
}>()
const selected = defineModel<string>('selected')
const { locale } = useI18n()

const grain = computed(() => props.grain ?? 'month')
const lang = computed(() => locale.value as Lang)
const accented = computed(() => selected.value || props.accent) // '' picks nothing
const labelEvery = computed(() => Math.ceil(props.periods.length / MOST_LABELS))
const shownSeries = computed(() => props.series.filter((s) => !s.isHidden))
const top = computed(() => Math.max(1, ...shownSeries.value.flatMap((s) => s.values)) * HEADROOM)
const shownValues = computed(() => shownSeries.value.flatMap((s) => s.values))
// A value's height in percent: from zero to the top, or, fitted, from the lowest to the highest.
function heightOf(value: number): number {
  if (!props.fitted) return (value / top.value) * 100
  const low = Math.min(...shownValues.value)
  const span = Math.max(...shownValues.value) - low
  return span > 0 ? FITTED_LOW + ((value - low) / span) * FITTED_SPAN : FITTED_LOW + FITTED_SPAN / 2
}
const percent = (value: number): string => `${heightOf(value).toFixed(1)}%`
const heightClass = computed(() => {
  if (props.compact) return 'h-[110px] gap-[3px]'
  return props.tall ? 'h-[190px] gap-2.5 border-b border-line' : 'h-[120px] gap-1.5 md:gap-2.5'
})
// A series' points in a 100-high box, one period 100 wide, centred in its slot.
function pointsOf(values: number[]): string {
  return values.map((value, index) => `${index * 100 + 50},${(100 - heightOf(value)).toFixed(1)}`).join(' L')
}
const lines = computed(() =>
  props.series.map((s) => ({ points: pointsOf(s.values), color: s.lineColor ?? s.color, isHidden: s.isHidden })),
)
const lineColor = computed(() => lines.value[0]?.color ?? 'var(--color-teal)')

function barLabel(period: string, index: number): string {
  if (props.labels) return props.labels[index] ?? ''
  if (index % labelEvery.value !== 0 && accented.value !== period) return ''
  const name = periodLabel(period, grain.value, lang.value)
  return props.compact && grain.value === 'month' ? name.charAt(0) : name
}
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <!-- Keyed by its periods, so a new span or grain draws the line again (chart-motion.css);
         the bars grow in again on their own, keyed by period. -->
    <div
      v-if="shape === 'line'"
      :key="periods.join()"
      class="cs-reveal relative border-b border-line"
      :class="heightClass"
      role="img"
      :aria-label="titles?.join(', ')"
    >
      <svg
        :viewBox="`0 0 ${periods.length * 100} 100`"
        preserveAspectRatio="none"
        class="absolute inset-0 size-full overflow-visible"
        aria-hidden="true"
      >
        <path
          class="cs-area cs-line"
          :class="{ 'opacity-0': lines[0]?.isHidden }"
          :d="`M${lines[0]?.points} L${periods.length * 100 - 50},100 L50,100 Z`"
          :fill="lineColor"
          fill-opacity="0.12"
        />
        <path
          v-for="(line, index) in lines"
          :key="index"
          class="cs-line"
          :class="{ 'opacity-0': line.isHidden }"
          :d="`M${line.points}`"
          fill="none"
          :stroke="line.color"
          :stroke-width="index === 0 ? 3.5 : 3"
          vector-effect="non-scaling-stroke"
          stroke-linecap="round"
          stroke-linejoin="round"
          :stroke-dasharray="index === 0 ? (solid ? undefined : '9 8') : '1 7'"
        />
      </svg>
      <span
        v-for="(value, index) in series[0]?.values ?? []"
        :key="index"
        class="cs-line absolute size-[7px] -translate-x-1/2 translate-y-1/2 rounded-full shadow-[0_0_0_2px_var(--card)]"
        :class="{ 'opacity-0': series[0]?.isHidden }"
        :style="{
          left: `${((index + 0.5) / periods.length) * 100}%`,
          bottom: percent(value),
          background: accented === periods[index] ? (series[0]?.accent ?? lineColor) : lineColor,
        }"
      />
    </div>
    <div v-else class="cs-bars relative flex items-end" :class="heightClass">
      <button
        v-for="(month, index) in periods"
        :key="month"
        type="button"
        class="flex h-full flex-1 flex-col items-center justify-end gap-1 rounded-t-xl transition-colors duration-(--dur-ui)"
        :class="selected !== undefined && selected === month ? 'bg-sunk' : ''"
        :style="{ '--i': index + 1 }"
        :disabled="selected === undefined"
        :aria-pressed="selected === month"
        :aria-label="titles?.[index] ?? periodTitle(month, grain, lang)"
        @click="selected = month"
      >
        <b
          v-if="showValues && !compact && selected === month"
          class="text-xs whitespace-nowrap"
          :class="valueTone === 'pos' ? 'text-pos' : 'text-neg'"
        >
          {{ formatCompact(series[0]?.values[index] ?? 0, currency) }}
        </b>
        <span class="flex h-full items-end gap-[3px]" :class="compact ? 'w-full' : 'w-[72%]'">
          <span
            v-for="(s, k) in series"
            :key="k"
            class="cs-bar flex-1 transition-[height,flex-grow,opacity,background-color] duration-[400ms] ease-pen"
            :class="[
              series.length > 1 ? 'rounded-t-[5px]' : compact ? 'rounded-t-md' : 'rounded-t-lg',
              { 'grow-0 opacity-0': s.isHidden },
            ]"
            :style="{
              height: s.isHidden ? '0%' : percent(s.values[index] ?? 0),
              background: accented === month ? s.accent : s.color,
            }"
          />
        </span>
      </button>
    </div>
    <div class="flex" :class="compact ? 'gap-[3px]' : 'gap-1.5 md:gap-2.5'" aria-hidden="true">
      <span
        v-for="(month, index) in periods"
        :key="month"
        class="flex-1 text-center text-xs"
        :class="accented === month ? 'font-bold text-ink' : 'text-muted'"
      >
        {{ barLabel(month, index) }}
      </span>
    </div>
  </div>
</template>
