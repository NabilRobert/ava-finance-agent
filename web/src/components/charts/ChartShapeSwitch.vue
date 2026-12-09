<script setup lang="ts">
// The Batang/Garis switch beside a chart's heading (boards Desktop, Wawasan, DesktopWawasan):
// two icon buttons, bars or a line, as a radio group whose names screen readers hear. The
// brand thumb slides to the picked one and its icon pops (chart-motion.css: .cs-thumb).
import { BarChart3, LineChart } from 'lucide-vue-next'

export type ChartShape = 'bars' | 'line'

const shape = defineModel<ChartShape>({ required: true })
const THUMB_STEP_PX = 36 // one button's width (34px) plus the 2px gap between them
const SHAPES = [
  { value: 'bars', icon: BarChart3, label: 'charts.bars' },
  { value: 'line', icon: LineChart, label: 'charts.line' },
] as const
</script>

<template>
  <span
    class="cs-switch relative flex shrink-0 gap-0.5 rounded-xl bg-sunk p-[3px]"
    role="radiogroup"
    :aria-label="$t('charts.kind')"
  >
    <span
      class="cs-thumb absolute top-[3px] left-[3px] h-7 w-[34px] rounded-[9px] bg-brand"
      :style="{ transform: `translateX(${shape === 'line' ? THUMB_STEP_PX : 0}px)` }"
      aria-hidden="true"
    />
    <button
      v-for="option in SHAPES"
      :key="option.value"
      type="button"
      role="radio"
      :aria-checked="shape === option.value"
      :title="$t(option.label)"
      class="relative grid h-7 w-[34px] place-items-center rounded-[9px] transition-colors duration-(--dur-ui)"
      :class="shape === option.value ? 'text-on-brand' : 'text-muted hover:bg-card'"
      :data-test="`shape-${option.value}`"
      @click="shape = option.value"
    >
      <component :is="option.icon" class="size-4" aria-hidden="true" />
      <span class="sr-only">{{ $t(option.label) }}</span>
    </button>
  </span>
</template>
