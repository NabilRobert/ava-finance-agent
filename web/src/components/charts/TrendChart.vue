<script setup lang="ts">
// Money per period with a Batang/Garis switch (boards Desktop, DesktopWawasan, Wawasan): the
// same numbers as bars or as a line (PeriodBars shape). The heading and its note go in the
// slots; the switch sits beside the heading.
import { BarChart3, LineChart } from 'lucide-vue-next'
import { ref } from 'vue'
import type { Grain } from '@/lib/dateRange'
import PeriodBars, { type BarSeries } from '@/components/PeriodBars.vue'

defineProps<{
  periods: string[]
  series: BarSeries[]
  grain?: Grain
  accent?: string
  average?: number
  currency?: string
  showValues?: boolean
  tall?: boolean
  compact?: boolean
  valueTone?: 'neg' | 'pos'
  titles?: string[]
}>()
const selected = defineModel<string>('selected')
const shape = ref<'bars' | 'line'>('bars')
const SHAPES = [
  { value: 'bars', icon: BarChart3, label: 'charts.bars' },
  { value: 'line', icon: LineChart, label: 'charts.line' },
] as const
</script>

<template>
  <section class="flex flex-col gap-3">
    <div class="flex items-center justify-between gap-3">
      <slot name="title" />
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
          @click="shape = option.value"
        >
          <component :is="option.icon" class="size-4" aria-hidden="true" />
          <span class="sr-only">{{ $t(option.label) }}</span>
        </button>
      </span>
    </div>
    <slot name="note" />
    <PeriodBars
      v-model:selected="selected"
      :periods="periods"
      :series="series"
      :grain="grain"
      :accent="accent"
      :average="average"
      :currency="currency"
      :show-values="showValues"
      :tall="tall"
      :compact="compact"
      :value-tone="valueTone"
      :titles="titles"
      :shape="shape"
    />
    <slot />
  </section>
</template>
