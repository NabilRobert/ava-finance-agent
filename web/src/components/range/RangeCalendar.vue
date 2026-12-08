<script setup lang="ts">
// A calendar to drag a span across, at the grain the caller picks: days (two months side
// by side, ending on the month in view), months (a year of them) or years (twelve at a time). Arrows page back and
// forth; a first tap waits while you page, so a span can run as far as you like. Names
// come from the person's language (Intl), never from a fixed list.
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  monthCells,
  periodBounds,
  periodKey,
  periodTitle,
  shiftMonth,
  weekdayInitials,
  yearCells,
  yearMonthCells,
  type DayRange,
  type Grain,
  type RangeCell,
} from '@/lib/dateRange'
import type { Lang } from '@/lib/preferences'
import RangeGrid, { type CellBlock } from './RangeGrid.vue'

const YEARS_SHOWN = 12
const COLUMNS: Record<Grain, number> = { day: 7, month: 4, year: 4 }

const props = defineProps<{ grain: Grain }>()
const range = defineModel<DayRange>({ required: true })
const { locale, t } = useI18n()
const lang = computed(() => locale.value as Lang)
// The page in view: a month for days, a year for months, the last of twelve years.
const view = ref(pageOf(range.value.to, props.grain))
const anchor = ref<RangeCell | null>(null)

function pageOf(day: string, grain: Grain): string {
  return grain === 'day' ? periodKey(day, 'month') : periodKey(day, 'year')
}

// A new grain or a range picked elsewhere (a preset) brings its end into view.
watch(
  () => [props.grain, range.value.to] as const,
  ([grain, to]) => {
    view.value = pageOf(to, grain)
    anchor.value = null
  },
)

function shifted(page: string, steps: number): string {
  if (props.grain !== 'day') {
    const years = props.grain === 'year' ? YEARS_SHOWN : 1
    return String(Number(page) + steps * years)
  }
  return shiftMonth(page, steps)
}

const blocks = computed<CellBlock[]>(() => {
  if (props.grain === 'year') return [{ cells: yearCells(view.value, YEARS_SHOWN) }]
  if (props.grain === 'month') return [{ title: view.value, cells: yearMonthCells(view.value, lang.value) }]
  const header = weekdayInitials(lang.value)
  return [shifted(view.value, -1), view.value].map((month) => ({
    title: periodTitle(month, 'month', lang.value),
    cells: monthCells(month, lang.value),
    header,
  }))
})

// The grid speaks in cells; a picked span is widened to whole periods of this grain.
const picked = computed<DayRange | null>({
  get: () => range.value,
  set: (span) => {
    if (!span) return
    const grain = props.grain
    range.value = {
      from: periodBounds(periodKey(span.from, grain), grain).from,
      to: periodBounds(periodKey(span.to, grain), grain).to,
    }
  },
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex items-center justify-between">
      <button
        type="button"
        class="grid size-10 place-items-center rounded-xs hover:bg-sunk"
        :aria-label="t('range.previous')"
        @click="view = shifted(view, -1)"
      >
        <ChevronLeft class="size-5" aria-hidden="true" />
      </button>
      <span v-if="anchor" class="text-sm text-muted" role="status">{{ t('range.pickEnd') }}</span>
      <button
        type="button"
        class="grid size-10 place-items-center rounded-xs hover:bg-sunk"
        :aria-label="t('range.next')"
        @click="view = shifted(view, 1)"
      >
        <ChevronRight class="size-5" aria-hidden="true" />
      </button>
    </div>
    <RangeGrid
      v-model="picked"
      v-model:anchor="anchor"
      :blocks="blocks"
      :columns="COLUMNS[grain]"
      :label="t('range.calendar')"
    />
  </div>
</template>
