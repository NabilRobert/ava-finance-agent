<script setup lang="ts">
// Months as bars, the design's way: teal bars with one month accented (this month, or
// the one picked) in a stronger colour and an ink label. One or two series side by side,
// an optional dashed average, and, when `selected` is bound, a month the person can pick.
// compact: the phone's version, shorter, single-letter months and no values.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { shortMonth } from '@/lib/dates'
import { formatCompact } from '@/lib/money'
import type { Lang } from '@/lib/preferences'

const HEADROOM = 1.08 // the tallest bar stops short of the top, so its value fits above

export interface BarSeries {
  values: number[]
  color: string // every month
  accent: string // the accented month
}

const props = defineProps<{
  months: string[] // YYYY-MM
  series: BarSeries[]
  accent?: string // the month to accent when none is picked
  average?: number
  showValues?: boolean
  tall?: boolean
  compact?: boolean
  currency?: string
}>()
const selected = defineModel<string>('selected')
const { locale } = useI18n()

const accented = computed(() => selected.value ?? props.accent)
const top = computed(() => Math.max(1, ...props.series.flatMap((s) => s.values)) * HEADROOM)
const percent = (value: number): string => `${((value / top.value) * 100).toFixed(1)}%`
const heightClass = computed(() => {
  if (props.compact) return 'h-[110px] gap-[3px]'
  return props.tall ? 'h-[190px] gap-2.5 border-b border-line' : 'h-[120px] gap-1.5 md:gap-2.5'
})
function monthLetter(month: string): string {
  const name = shortMonth(locale.value as Lang, month)
  return props.compact ? name.charAt(0) : name
}
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <div class="relative flex items-end" :class="heightClass">
      <span
        v-if="average"
        class="absolute inset-x-0 border-t border-dashed border-muted opacity-60"
        :style="{ bottom: percent(average) }"
      />
      <button
        v-for="(month, index) in months"
        :key="month"
        class="flex h-full flex-1 flex-col items-center justify-end gap-1 rounded-t-xs transition-colors duration-(--dur-ui)"
        :class="selected !== undefined && selected === month ? 'bg-sunk' : ''"
        :disabled="selected === undefined"
        :aria-pressed="selected === month"
        :aria-label="shortMonth(locale as Lang, month)"
        @click="selected = month"
      >
        <span v-if="showValues && !compact && selected === month" class="text-xs font-semibold whitespace-nowrap">
          {{ formatCompact(series[0]?.values[index] ?? 0, currency) }}
        </span>
        <span class="flex h-full items-end gap-0.5" :class="compact ? 'w-full' : 'w-[72%]'">
          <span
            v-for="(s, k) in series"
            :key="k"
            class="flex-1 rounded-t-xs transition-[height,background-color] duration-[400ms] ease-pen"
            :style="{ height: percent(s.values[index] ?? 0), background: accented === month ? s.accent : s.color }"
          />
        </span>
      </button>
    </div>
    <div class="flex" :class="compact ? 'gap-[3px]' : 'gap-1.5 md:gap-2.5'" aria-hidden="true">
      <span
        v-for="month in months"
        :key="month"
        class="flex-1 text-center text-xs"
        :class="accented === month ? 'font-semibold text-ink' : 'text-muted'"
      >
        {{ monthLetter(month) }}
      </span>
    </div>
  </div>
</template>
