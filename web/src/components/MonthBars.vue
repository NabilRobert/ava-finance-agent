<script setup lang="ts">
// Months as bars: one or two series side by side (spending, income), an optional dashed
// average, and, when `selected` is bound, a month the person can pick. Plain SVG-free
// boxes: twelve bars need no chart library.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { shortMonth } from '@/lib/dates'
import { formatCompact } from '@/lib/money'
import type { Lang } from '@/lib/preferences'

const HEADROOM = 1.08 // the tallest bar stops short of the top, so its value fits above

const props = defineProps<{
  months: string[] // YYYY-MM
  series: { values: number[]; color: string }[]
  average?: number
  showValues?: boolean
  tall?: boolean
}>()
const selected = defineModel<string>('selected')
const { locale } = useI18n()

const top = computed(() => Math.max(1, ...props.series.flatMap((s) => s.values)) * HEADROOM)
const percent = (value: number): string => `${((value / top.value) * 100).toFixed(1)}%`
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <div
      class="relative flex items-end gap-1.5 md:gap-2.5"
      :class="tall ? 'h-[190px] border-b border-line' : 'h-[120px]'"
    >
      <span
        v-if="average"
        class="absolute inset-x-0 border-t border-dashed border-muted opacity-60"
        :style="{ bottom: percent(average) }"
      />
      <button
        v-for="(month, index) in months"
        :key="month"
        class="flex h-full flex-1 flex-col items-center justify-end gap-1 rounded-t-xs transition-colors duration-150"
        :class="selected === month ? 'bg-sunk' : ''"
        :disabled="selected === undefined"
        :aria-pressed="selected === month"
        @click="selected = month"
      >
        <span v-if="showValues && selected === month" class="text-xs font-semibold whitespace-nowrap">
          {{ formatCompact(series[0]?.values[index] ?? 0) }}
        </span>
        <span class="flex w-[72%] items-end gap-0.5" style="height: 100%">
          <span
            v-for="(s, k) in series"
            :key="k"
            class="flex-1 rounded-t-xs transition-[height] duration-[400ms] ease-pen"
            :style="{
              height: percent(s.values[index] ?? 0),
              background: s.color,
              opacity: selected && selected !== month ? 0.55 : 1,
            }"
          />
        </span>
      </button>
    </div>
    <div class="flex gap-1.5 md:gap-2.5">
      <span
        v-for="month in months"
        :key="month"
        class="flex-1 text-center text-xs"
        :class="selected === month ? 'font-semibold text-ink' : 'text-muted'"
      >
        {{ shortMonth(locale as Lang, month) }}
      </span>
    </div>
  </div>
</template>
