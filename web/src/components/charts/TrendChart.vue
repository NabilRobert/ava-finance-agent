<script setup lang="ts">
// Money per period with a Batang/Garis switch (boards Desktop, DesktopWawasan, Wawasan): the
// same numbers as bars or as a line (PeriodBars shape). The heading and its note go in the
// slots; the switch sits beside the heading. No average line: people found it no help.
// On a phone the bars are PeriodBars' compact ones, with one-letter months: twelve full
// month names ("Sept") are wider than a 360px phone's card and pushed the page wider.
import { ref } from 'vue'
import type { Grain } from '@/lib/dateRange'
import PeriodBars, { type BarSeries } from '@/components/charts/PeriodBars.vue'
import ChartShapeSwitch, { type ChartShape } from './ChartShapeSwitch.vue'

defineProps<{
  periods: string[]
  series: BarSeries[]
  grain?: Grain
  accent?: string
  currency?: string
  showValues?: boolean
  tall?: boolean
  valueTone?: 'neg' | 'pos'
  titles?: string[]
}>()
const selected = defineModel<string>('selected')
const shape = ref<ChartShape>('bars')
</script>

<template>
  <section class="flex flex-col gap-3">
    <div class="flex items-center justify-between gap-3">
      <slot name="title" />
      <ChartShapeSwitch v-model="shape" />
    </div>
    <slot name="note" />
    <PeriodBars
      v-for="isCompact in [false, true]"
      :key="String(isCompact)"
      v-model:selected="selected"
      :class="isCompact ? 'md:hidden' : 'max-md:hidden'"
      :periods="periods"
      :series="series"
      :grain="grain"
      :accent="accent"
      :currency="currency"
      :show-values="showValues"
      :tall="tall"
      :compact="isCompact"
      :value-tone="valueTone"
      :titles="titles"
      :shape="shape"
    />
    <slot />
  </section>
</template>
