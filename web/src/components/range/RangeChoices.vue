<script setup lang="ts">
// The ways to change a span (board RangePicker): quick ranges, how much one bar counts (a day,
// a month, a year; left out when `grainless`) and a calendar to drag across, then Selesai.
// RangePicker shows them in the phone's sheet (`stacked`: the bar choice across the width) or
// in the desktop's menu. Presets come from today and the oldest entry's day.
import { computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { fittingGrain, GRAINS, isTooFine, presets, sameRange, type DayRange, type Grain } from '@/lib/dateRange'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import RangeCalendar from './RangeCalendar.vue'

const props = defineProps<{ today: string; firstDay: string | null; grainless?: boolean; stacked?: boolean }>()
const range = defineModel<DayRange>('range', { required: true })
const grain = defineModel<Grain>('grain', { required: true })
defineEmits<{ done: [] }>()
const { t } = useI18n()

const quickRanges = computed(() => presets(props.today, props.firstDay))
const grains = computed(() => GRAINS.map((value) => ({ value, label: t(`range.grains.${value}`) })))
const isGrainTooFine = computed(() => isTooFine(range.value, grain.value))

// A quick range brings the grain that reads best for it; the calendar keeps the grain.
function pickPreset(span: DayRange): void {
  range.value = span
  grain.value = fittingGrain(span)
}

function pickGrain(next: Grain): void {
  grain.value = isTooFine(range.value, next) ? 'month' : next
}

// A span dragged or tapped past a year of days moves to one bar per month.
watch(range, (span) => {
  if (isTooFine(span, grain.value)) grain.value = 'month'
})
</script>

<template>
  <div class="flex flex-wrap gap-2">
    <button
      v-for="preset in quickRanges"
      :key="preset.key"
      type="button"
      class="h-[34px] rounded-xl border px-3 text-sm font-semibold"
      :class="sameRange(preset.range, range) ? 'border-brand bg-brand text-on-brand' : 'border-line bg-card'"
      :data-preset="preset.key"
      @click="pickPreset(preset.range)"
    >
      {{ t(`range.presets.${preset.key}`) }}
    </button>
  </div>
  <div v-if="!grainless" class="flex flex-wrap items-center gap-3">
    <span class="text-sm whitespace-nowrap text-muted">{{ t('range.grain') }}</span>
    <SegmentedControl
      :class="stacked ? 'flex-1' : ''"
      :model-value="grain"
      :options="grains"
      :label="t('range.grain')"
      :stretch="stacked"
      dense
      @update:model-value="pickGrain"
    />
    <span v-if="isGrainTooFine" class="text-sm text-muted">{{ t('range.tooFine') }}</span>
  </div>
  <RangeCalendar v-model="range" :grain="grain" />
  <button type="button" class="btn btn-primary" :class="stacked ? '' : 'self-end'" @click="$emit('done')">
    {{ t('range.done') }}
  </button>
</template>
