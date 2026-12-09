<script setup lang="ts">
// Catatan's filters (boards Entries, DesktopEntries). Desktop: the range button ("1–31 Desember
// 2026", any span), Pengeluaran/Pemasukan/Semua, the category menu, Rp / ¥ and the totals.
// Phone: a month button ("Des 2026") beside Rp / ¥, Keluar/Masuk/Semua across the width, then
// the counts line. The page owns the filters (v-model) and the counts.
import { Calendar } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { INCOME_CATEGORIES, SPENDING_CATEGORIES, colorOf } from '@/lib/categories'
import type { Currency } from '@/lib/money'
import { monthLabel, rangeLabel, shortMonthYear } from '@/lib/dates'
import { periodBounds, presets, sameRange, type DayRange } from '@/lib/dateRange'
import { formatMoney } from '@/lib/money'
import { recentMonths } from '@/lib/month'
import type { Option } from '@/lib/options'
import type { Lang } from '@/lib/preferences'
import type { Entry } from '@/lib/types'
import CurrencySwitch from '@/components/CurrencySwitch.vue'
import PickerMenu from '@/components/PickerMenu.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import RangePicker from '@/components/range/RangePicker.vue'

export type Direction = '' | Entry['direction']
export interface EntryCounts {
  shown: number
  spending: number
  income: number
}

const MONTHS_OFFERED = 12
const ALL_TIME = 'all' // the phone menu's "every month"
const OTHER_SPAN = 'span' // the phone menu's value while a span from the desktop is shown

const props = defineProps<{
  today: string
  firstDay: string | null
  currencies: Currency[]
  currency: string
  counts: EntryCounts | null // null while loading
  isLoading: boolean
}>()
const range = defineModel<DayRange>('range', { required: true })
const direction = defineModel<Direction>('direction', { required: true })
const category = defineModel<string>('category', { required: true })
const { t, locale } = useI18n()
const lang = computed(() => locale.value as Lang)

const allTime = computed(() => presets(props.today, props.firstDay).find((preset) => preset.key === 'allTime')!.range)
const months = computed(() => recentMonths(MONTHS_OFFERED))
// The phone's month menu: the month in view, every month, or the span picked on a desktop.
const monthChoice = computed({
  get: () => {
    if (sameRange(range.value, allTime.value)) return ALL_TIME
    return months.value.find((month) => sameRange(range.value, periodBounds(month, 'month'))) ?? OTHER_SPAN
  },
  set: (choice: string) => {
    if (choice === OTHER_SPAN) return
    range.value = choice === ALL_TIME ? allTime.value : periodBounds(choice, 'month')
  },
})
const monthOptions = computed(() => [
  ...months.value.map((value) => ({ value, label: monthLabel(lang.value, value) })),
  { value: ALL_TIME, label: t('entries.allMonths') },
])
const monthShort = computed(() => {
  if (monthChoice.value === ALL_TIME) return t('entries.allMonths')
  if (monthChoice.value === OTHER_SPAN) return rangeLabel(lang.value, range.value.from, range.value.to)
  return shortMonthYear(lang.value, monthChoice.value)
})
const monthAria = computed(() => {
  const shown = monthOptions.value.find((option) => option.value === monthChoice.value)?.label ?? monthShort.value
  return t('entries.monthIs', { month: shown })
})
const categoryOptions = computed(() => [
  { value: '', label: t('common.allCategories') },
  ...[...SPENDING_CATEGORIES, ...INCOME_CATEGORIES].map((value) => ({ value, label: value, color: colorOf(value) })),
])
const directions = computed((): (Option<Direction> & { short: string })[] => [
  { value: 'spending', label: t('common.spending'), short: t('common.out') },
  { value: 'income', label: t('common.income'), short: t('common.in') },
  { value: '', label: t('common.all'), short: t('common.all') },
])
const shortDirections = computed(() => directions.value.map(({ value, short }) => ({ value, label: short })))
const money = (amount: number): string => formatMoney(amount, props.currency)
</script>

<template>
  <div class="flex flex-col gap-2.5 md:gap-0" :class="isLoading ? '[&>*:not([data-test=totals])]:opacity-55' : ''">
    <div class="flex items-center gap-2.5 md:flex-wrap md:gap-3">
      <RangePicker
        v-model:range="range"
        class="max-md:hidden"
        :grain="'day'"
        :today="today"
        :first-day="firstDay"
        grainless
      />
      <PickerMenu
        v-model="monthChoice"
        class="flex-1 shadow-[0_2px_8px_rgb(28_36_82/0.06)] md:hidden"
        :options="monthOptions"
        :label="monthAria"
        :short="monthShort"
        :icon="Calendar"
      />
      <SegmentedControl
        v-model="direction"
        class="max-md:hidden"
        :options="directions"
        :label="$t('entries.direction')"
      />
      <PickerMenu v-model="category" class="max-md:hidden" :options="categoryOptions" :label="$t('common.category')" />
      <CurrencySwitch :available="currencies" />
      <div v-if="counts" class="flex gap-5 text-[15px] whitespace-nowrap max-md:hidden md:ml-auto" data-test="totals">
        <span class="text-muted">{{ $t('common.entriesCount', { n: counts.shown }) }}</span>
        <span
          >{{ $t('common.out') }} <b class="text-neg">{{ money(counts.spending) }}</b></span
        >
        <span
          >{{ $t('common.in') }} <b class="text-pos">+{{ money(counts.income) }}</b></span
        >
      </div>
    </div>
    <SegmentedControl
      v-model="direction"
      class="md:hidden"
      :options="shortDirections"
      :label="$t('entries.direction')"
      stretch
    />
    <span v-if="counts" class="flex flex-wrap gap-x-3.5 text-sm whitespace-nowrap text-muted md:hidden">
      <span>{{ $t('common.entriesCount', { n: counts.shown }) }}</span>
      <span
        >{{ $t('common.out') }} <span class="font-semibold text-neg">{{ money(counts.spending) }}</span></span
      >
      <span class="font-semibold text-pos">+{{ money(counts.income) }}</span>
    </span>
  </div>
</template>
