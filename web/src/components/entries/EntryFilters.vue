<script setup lang="ts">
// Catatan's filters (boards Entries, DesktopEntries). Desktop: the range button ("1–31 Desember
// 2026", any span), Pengeluaran/Pemasukan/Semua, the search, Rp / ¥ and the totals. Category and receipt
// are filtered in the table's own column headers (ColumnFilter).
// Phone: a month button ("Des 2026") beside Rp / ¥, Keluar/Masuk/Semua across the width, the
// search, then the counts line. The page owns the filters (v-model) and the counts.
import { Calendar } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Currency } from '@/lib/money'
import { monthLabel, rangeLabel, shortMonthYear } from '@/lib/dates'
import { periodBounds, presets, sameRange, type DayRange } from '@/lib/dateRange'
import { moneyText } from '@/lib/money'
import { recentMonths } from '@/lib/month'
import type { Option } from '@/lib/options'
import type { Lang } from '@/lib/preferences'
import type { Entry } from '@/lib/types'
import CurrencySwitch from '@/components/ui/CurrencySwitch.vue'
import OdometerAmount from '@/components/ui/OdometerAmount.vue'
import PickerMenu from '@/components/ui/PickerMenu.vue'
import SearchBox from '@/components/ui/SearchBox.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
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
const search = defineModel<string>('search', { required: true })
const isSearchWaiting = defineModel<boolean>('searchWaiting', { default: false }) // typed, not yet searched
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
const directions = computed((): (Option<Direction> & { short: string })[] => [
  { value: 'spending', label: t('common.spending'), short: t('common.out') },
  { value: 'income', label: t('common.income'), short: t('common.in') },
  { value: '', label: t('common.all'), short: t('common.all') },
])
const shortDirections = computed(() => directions.value.map(({ value, short }) => ({ value, label: short })))
// Before the counts arrive the totals show as zeros and roll in (OdometerAmount).
const isCounting = computed(() => props.counts === null)
const money = (amount: number): string => moneyText(amount, props.currency, isCounting.value)
const LOADING_COUNT = 10 // the count's shape while loading: two digits, "00 catatan"
const countText = computed(() => t('common.entriesCount', { n: props.counts?.shown ?? LOADING_COUNT }))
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
      <SearchBox
        v-model="search"
        v-model:waiting="isSearchWaiting"
        class="w-60 max-md:hidden"
        :label="$t('entries.search')"
        :placeholder="$t('entries.searchHint')"
        :clear-label="$t('entries.clearSearch')"
      />
      <CurrencySwitch :available="currencies" />
      <div class="flex gap-5 text-[15px] whitespace-nowrap max-md:hidden md:ml-auto" data-test="totals">
        <OdometerAmount class="text-muted" :text="countText" :is-loading="isCounting" />
        <span
          >{{ $t('common.out') }}
          <OdometerAmount class="font-bold text-neg" :text="money(counts?.spending ?? 0)" :is-loading="isCounting"
        /></span>
        <span
          >{{ $t('common.in') }}
          <OdometerAmount class="font-bold text-pos" :text="`+${money(counts?.income ?? 0)}`" :is-loading="isCounting"
        /></span>
      </div>
    </div>
    <SegmentedControl
      v-model="direction"
      class="md:hidden"
      :options="shortDirections"
      :label="$t('entries.direction')"
      stretch
    />
    <SearchBox
      v-model="search"
      v-model:waiting="isSearchWaiting"
      class="md:hidden"
      :label="$t('entries.search')"
      :placeholder="$t('entries.searchHint')"
      :clear-label="$t('entries.clearSearch')"
    />
    <span class="flex flex-wrap gap-x-3.5 text-sm whitespace-nowrap text-muted md:hidden">
      <OdometerAmount :text="countText" :is-loading="isCounting" />
      <span
        >{{ $t('common.out') }}
        <OdometerAmount class="font-semibold text-neg" :text="money(counts?.spending ?? 0)" :is-loading="isCounting"
      /></span>
      <OdometerAmount
        class="font-semibold text-pos"
        :text="`+${money(counts?.income ?? 0)}`"
        :is-loading="isCounting"
      />
    </span>
  </div>
</template>
