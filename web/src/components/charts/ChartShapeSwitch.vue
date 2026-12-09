<script setup lang="ts">
// The Batang/Garis switch beside a chart's heading (boards Desktop, Wawasan, DesktopWawasan):
// two icon buttons, bars or a line, as a radio group whose names screen readers hear.
import { BarChart3, LineChart } from 'lucide-vue-next'

export type ChartShape = 'bars' | 'line'

const shape = defineModel<ChartShape>({ required: true })
const SHAPES = [
  { value: 'bars', icon: BarChart3, label: 'charts.bars' },
  { value: 'line', icon: LineChart, label: 'charts.line' },
] as const
</script>

<template>
  <span class="flex shrink-0 gap-0.5 rounded-xl bg-sunk p-[3px]" role="radiogroup" :aria-label="$t('charts.kind')">
    <button
      v-for="option in SHAPES"
      :key="option.value"
      type="button"
      role="radio"
      :aria-checked="shape === option.value"
      :title="$t(option.label)"
      class="grid h-7 w-[34px] place-items-center rounded-[9px] transition-colors duration-(--dur-ui)"
      :class="shape === option.value ? 'bg-brand text-on-brand' : 'text-muted hover:bg-card'"
      :data-test="`shape-${option.value}`"
      @click="shape = option.value"
    >
      <component :is="option.icon" class="size-4" aria-hidden="true" />
      <span class="sr-only">{{ $t(option.label) }}</span>
    </button>
  </span>
</template>
