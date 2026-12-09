<script setup lang="ts">
// A button that says the span in view ("1 Okt – 8 Des 2026") and opens the ways to change
// it (RangeChoices). The caller owns the range and grain (v-model); presets come from today
// and the oldest entry's day, so nothing here is fixed. Any page that shows a span can use
// it; grainless leaves out the bar choice, for a page with no chart (Catatan). On a phone
// the choices open as a bottom sheet (board RangePicker); on a desktop, as a menu under the
// button. Escape closes either.
import { CalendarRange, ChevronDown } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { rangeLabel } from '@/lib/dates'
import type { DayRange, Grain } from '@/lib/dateRange'
import type { Lang } from '@/lib/preferences'
import OverlayPanel from '@/components/OverlayPanel.vue'
import RangeChoices from './RangeChoices.vue'

const PHONE = '(max-width: 767px)'

defineProps<{ today: string; firstDay: string | null; grainless?: boolean }>()
const range = defineModel<DayRange>('range', { required: true })
const grain = defineModel<Grain>('grain', { required: true })
const { locale, t } = useI18n()
const isOpen = ref(false)
const isSheet = ref(false) // opened as the phone's sheet: decided when it opens
const label = computed(() => rangeLabel(locale.value as Lang, range.value.from, range.value.to))

function toggle(): void {
  isSheet.value = window.matchMedia?.(PHONE).matches ?? false
  isOpen.value = !isOpen.value
}
</script>

<template>
  <div class="relative" @keydown.esc="isOpen = false">
    <button
      type="button"
      class="flex h-11 items-center gap-2.5 rounded-[14px] border border-line bg-card px-3.5 text-[15px] font-semibold whitespace-nowrap hover:border-brand-ink"
      :aria-label="t('range.open')"
      :aria-expanded="isOpen"
      data-test="range-picker"
      @click="toggle"
    >
      <CalendarRange class="size-4 text-muted" aria-hidden="true" />
      <span>{{ label }}</span>
      <ChevronDown class="size-4 text-muted" aria-hidden="true" />
    </button>
    <OverlayPanel v-if="isOpen && isSheet" kind="sheet" :label="t('range.open')" @close="isOpen = false">
      <div class="flex flex-col gap-3.5 px-5 pt-2.5 pb-6">
        <span class="h-1 w-10 self-center rounded-sm bg-(--other)" aria-hidden="true" />
        <h2 class="m-0 text-xl">{{ t('range.open') }}</h2>
        <RangeChoices
          v-model:range="range"
          v-model:grain="grain"
          :today="today"
          :first-day="firstDay"
          :grainless="grainless"
          stacked
          @done="isOpen = false"
        />
      </div>
    </OverlayPanel>
    <template v-else-if="isOpen">
      <div class="fixed inset-0 z-20" @click="isOpen = false" />
      <div
        class="absolute top-12 left-0 z-30 flex w-[min(640px,calc(100vw-32px))] flex-col gap-4 rounded-3xl border border-line bg-card p-5 shadow-(--shadow-pop) animate-drop"
        role="dialog"
        :aria-label="t('range.open')"
      >
        <RangeChoices
          v-model:range="range"
          v-model:grain="grain"
          :today="today"
          :first-day="firstDay"
          :grainless="grainless"
          @done="isOpen = false"
        />
      </div>
    </template>
  </div>
</template>
