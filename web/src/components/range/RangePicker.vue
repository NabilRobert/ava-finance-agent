<script setup lang="ts">
// A button that says the span in view ("1 Okt – 8 Des 2026") and opens the ways to change
// it: quick ranges, how much one bar counts (a day, a month, a year) and a calendar to drag
// across. The caller owns the range and grain (v-model); presets come from today and the
// oldest entry's day, so nothing here is fixed. Any page that shows a span can use it;
// grainless leaves out the bar choice, for a page with no chart (Catatan).
import { CalendarRange, ChevronDown } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { rangeLabel } from '@/lib/dates'
import { fittingGrain, GRAINS, isTooFine, presets, sameRange, type DayRange, type Grain } from '@/lib/dateRange'
import type { Lang } from '@/lib/preferences'
import SegmentedControl from '@/components/SegmentedControl.vue'
import RangeCalendar from './RangeCalendar.vue'

const props = defineProps<{ today: string; firstDay: string | null; grainless?: boolean }>()
const range = defineModel<DayRange>('range', { required: true })
const grain = defineModel<Grain>('grain', { required: true })
const { locale, t } = useI18n()
const isOpen = ref(false)

const label = computed(() => rangeLabel(locale.value as Lang, range.value.from, range.value.to))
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
  <div class="relative">
    <button
      type="button"
      class="flex h-11 items-center gap-2.5 rounded-xl border border-line bg-card px-3.5 text-base whitespace-nowrap hover:border-brand-ink"
      :aria-label="t('range.open')"
      :aria-expanded="isOpen"
      data-test="range-picker"
      @click="isOpen = !isOpen"
    >
      <CalendarRange class="size-4 text-muted" aria-hidden="true" />
      <span>{{ label }}</span>
      <ChevronDown class="size-4 text-muted" aria-hidden="true" />
    </button>
    <div v-if="isOpen" class="fixed inset-0 z-20" @click="isOpen = false" />
    <div
      v-if="isOpen"
      class="absolute top-12 left-0 z-30 flex w-[min(640px,calc(100vw-32px))] flex-col gap-4 rounded-xl border border-line bg-card p-4 shadow-[0_18px_44px_rgb(6_24_32/0.2)] animate-drop"
      role="dialog"
      :aria-label="t('range.open')"
    >
      <div class="flex flex-wrap gap-2">
        <button
          v-for="preset in quickRanges"
          :key="preset.key"
          type="button"
          class="h-9 rounded-xl border px-3 text-sm"
          :class="sameRange(preset.range, range) ? 'border-brand-ink bg-sunk font-semibold' : 'border-line'"
          :data-preset="preset.key"
          @click="pickPreset(preset.range)"
        >
          {{ t(`range.presets.${preset.key}`) }}
        </button>
      </div>
      <div v-if="!grainless" class="flex flex-wrap items-center gap-3">
        <span class="text-sm text-muted">{{ t('range.grain') }}</span>
        <SegmentedControl
          :model-value="grain"
          :options="grains"
          :label="t('range.grain')"
          @update:model-value="pickGrain"
        />
        <span v-if="isGrainTooFine" class="text-sm text-muted">{{ t('range.tooFine') }}</span>
      </div>
      <RangeCalendar v-model="range" :grain="grain" />
      <button type="button" class="btn btn-primary self-end" @click="isOpen = false">{{ t('range.done') }}</button>
    </div>
  </div>
</template>
