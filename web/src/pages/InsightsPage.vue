<script setup lang="ts">
// Trends over any span, with the span at a glance as Home shows a month. The span, picked
// on RangePicker (quick ranges, or dragging across a calendar), lives in the page's
// address. The chart shows money per day, month or year; picking a bar focuses the rest on
// it: the summary card and stats, the categories, the biggest entries and the weekdays,
// each compared with the span before or the same span a year earlier. Yosan sums everything
// (GET /api/entries/totals and /highlights). One currency at a time (Rp / ¥ switch, D39).
import type { Option } from '@/lib/options'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { currenciesIn, shownCurrency } from '@/lib/currency'
import { rangeLabel } from '@/lib/dates'
import {
  periodBounds,
  periodKey,
  periodLabel,
  periodsIn,
  periodTitle,
  cutAtToday,
  presets,
  previousPeriod,
  previousRange,
  rangeForGrain,
  rangeFromQuery,
  rangeToQuery,
  sameLengthAs,
  sameRange,
  yearEarlier,
  type DayRange,
  type Grain,
} from '@/lib/dateRange'
import { loadHighlights, loadTotals } from '@/lib/entries'
import { useSpanChart } from '@/lib/spanChart'
import { biggestOf, daysSoFar, uncategorisedIn } from '@/lib/highlights'
import { localIsoDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { session, usableBusinesses } from '@/lib/session'
import type { Entry, RangeHighlights, RangeTotals } from '@/lib/types'
import CurrencySwitch from '@/components/CurrencySwitch.vue'
import EntryRows from '@/components/EntryRows.vue'
import ErrorState from '@/components/ErrorState.vue'
import SpanCategories from '@/components/insights/SpanCategories.vue'
import SpanChart, { type Kind } from '@/components/insights/SpanChart.vue'
import SpanSummary from '@/components/insights/SpanSummary.vue'
import SpanWeekdays from '@/components/insights/SpanWeekdays.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import RangePicker from '@/components/range/RangePicker.vue'
import SectionHead from '@/components/SectionHead.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import UncategorisedNote from '@/components/UncategorisedNote.vue'

type Compare = 'before' | 'yearAgo'
const today = localIsoDate()
const DEFAULT_GRAIN: Grain = 'month'
const defaultRange = (): DayRange => presets(today, null).find((preset) => preset.key === 'last12')!.range

const { t, locale } = useI18n()
const router = useRouter() // absent in a bare mount: the span then lives only here
const fromAddress = rangeFromQuery(router?.currentRoute.value.query ?? {})
const range = ref<DayRange>(fromAddress?.range ?? defaultRange())
const grain = ref<Grain>(fromAddress?.grain ?? DEFAULT_GRAIN)
const kind = ref<Kind>('spending')
const compare = ref<Compare>('before')
// The bar picked, or null for the whole span. It starts on today's period, as the
// month cards did, when today is in view.
const selected = ref<string | null>(null)
// The chart's v-model: '' while the whole span is in focus, so every bar stays clickable.
const picked = computed({
  get: () => selected.value ?? '',
  set: (period: string) => {
    selected.value = period || null
  },
})
const hidden = ref(new Set<string>())
const focus = ref<RangeTotals | null>(null)
const before = ref<RangeTotals | null>(null)
const highlights = ref<RangeHighlights | null>(null)
const isBroken = ref(false)
const spanChart = useSpanChart({
  range,
  grain,
  isYearAgo: () => compare.value === 'yearAgo',
  businessId: () => session.businessId,
})
const { totals: chart, yearAgo: yearAgoChart } = spanChart
// The chart's own grain: the one its bars were loaded for, until the next arrives.
const chartTodayPeriod = computed(() => periodKey(today, spanChart.grain.value))
const isFocusLoading = ref(true)
let focusRequest = 0 // when picks overlap, only the newest one's answer is shown

const lang = computed(() => locale.value as Lang)
const periods = computed(() => periodsIn(range.value, grain.value))
const todayPeriod = computed(() => periodKey(today, grain.value))
const currencies = computed(() => currenciesIn({}, chart.value?.periods))
const currency = computed(() => shownCurrency(currencies.value))
const isBusiness = computed(() => usableBusinesses().some((b) => b.business_id === session.businessId))
const directionShown = computed<Entry['direction']>(() => (kind.value === 'income' ? 'income' : 'spending'))
// What the page focuses on, and what it's compared with: the bar picked and the one before
// it, or the whole span and the same number of days before it; or either a year earlier.
// A focus running into the future is compared only up to today's day.
const focusRange = computed(() => (selected.value ? periodBounds(selected.value, grain.value) : range.value))
const beforeRange = computed(() => {
  const lived = cutAtToday(focusRange.value, today)
  if (compare.value === 'yearAgo') return yearEarlier(lived)
  if (!selected.value) return previousRange(lived)
  return sameLengthAs(periodBounds(previousPeriod(selected.value, grain.value), grain.value), lived)
})
// A bar's name ("Desember 2026") when the span is one whole bar, else its days.
function spanName(span: DayRange, period: string | null): string {
  return period ? periodTitle(period, grain.value, lang.value) : rangeLabel(lang.value, span.from, span.to)
}
const focusName = computed(() => spanName(focusRange.value, selected.value))
// The compared span by its bar's name when it's a whole bar ("November 2026"), else its days.
const beforeName = computed(() => {
  const period = periodKey(beforeRange.value.from, grain.value)
  const isWholeBar = selected.value !== null && sameRange(beforeRange.value, periodBounds(period, grain.value))
  return spanName(beforeRange.value, isWholeBar ? period : null)
})
const focusShort = computed(() =>
  selected.value ? periodLabel(selected.value, grain.value, lang.value) : t('insights.wholeRange'),
)
const compareLabel = computed(() => (compare.value === 'yearAgo' ? t('highlights.vsYearAgo') : t('insights.vsLast')))
const biggest = computed(() => biggestOf(highlights.value?.biggest ?? [], directionShown.value, currency.value))
const isFiltered = computed(
  () =>
    !sameRange(range.value, defaultRange()) ||
    grain.value !== DEFAULT_GRAIN ||
    kind.value !== 'spending' ||
    compare.value !== 'before' ||
    hidden.value.size > 0,
)
const kindsShort = computed((): Option<Kind>[] => [
  { value: 'spending', label: t('common.out') },
  { value: 'income', label: t('common.in') },
  { value: 'both', label: t('common.all') },
])
const kinds = computed((): Option<Kind>[] => [
  { value: 'spending', label: t('common.spending') },
  { value: 'income', label: t('common.income') },
  { value: 'both', label: t('common.both') },
])
const compares = computed((): Option<Compare>[] => [
  { value: 'before', label: t('highlights.compareTo.before') },
  { value: 'yearAgo', label: t('highlights.compareTo.yearAgo') },
])

function startingPick(): string | null {
  return periods.value.includes(todayPeriod.value) ? todayPeriod.value : null
}

async function loadFocus(): Promise<void> {
  const request = ++focusRequest
  isFocusLoading.value = true
  try {
    // Only the categories are read from the totals, so one bar for the span is enough.
    const [now, then, found] = await Promise.all([
      loadTotals(session.businessId, focusRange.value, 'year'),
      loadTotals(session.businessId, beforeRange.value, 'year'),
      loadHighlights(session.businessId, focusRange.value),
    ])
    if (request !== focusRequest) return
    focus.value = now
    before.value = then
    highlights.value = found
  } finally {
    if (request === focusRequest) isFocusLoading.value = false
  }
}

// The chart and the focus arrive together, so the page fills in one step. A new span or
// grain loads quietly: what's shown stays, dimmed, and changes once the new figures are in
// (useSpanChart); only a new business starts again from the placeholders.
async function load(quietly = false): Promise<void> {
  if (!quietly) {
    spanChart.forget()
    focus.value = null
  }
  try {
    await Promise.all([spanChart.load(), loadFocus()])
    isBroken.value = false
  } catch {
    isBroken.value = true
  }
}

// The chart's Hari/Bulan/Tahun: the grain, with a span that reads at it (rangeForGrain);
// the watch below reloads.
function pickGrain(next: Grain): void {
  range.value = rangeForGrain(range.value, next, today, chart.value?.first_day ?? null)
  grain.value = next
}

function reset(): void {
  range.value = defaultRange()
  grain.value = DEFAULT_GRAIN
  kind.value = 'spending'
  compare.value = 'before'
  hidden.value = new Set()
}

onMounted(() => {
  selected.value = startingPick()
  void load()
})
watch(
  () => session.businessId,
  () => load(),
)
// A new span or grain: the address follows, the whole span is in focus, and it all loads.
watch([range, grain], () => {
  router?.replace({ query: rangeToQuery(range.value, grain.value) })
  selected.value = null
  void load(true)
})
watch(selected, () => loadFocus().catch(() => (isBroken.value = true)))
watch(compare, () => Promise.all([loadFocus(), spanChart.loadYearAgo()]).catch(() => (isBroken.value = true)))
</script>

<template>
  <div class="flex flex-col gap-[18px] md:gap-6">
    <div class="flex flex-wrap items-center gap-3 max-md:flex-col max-md:items-stretch max-md:gap-2">
      <SegmentedControl
        v-model="kind"
        class="md:hidden"
        :options="kindsShort"
        :label="$t('entries.direction')"
        stretch
        dense
      />
      <RangePicker v-model:range="range" v-model:grain="grain" :today="today" :first-day="chart?.first_day ?? null" />
      <SegmentedControl v-model="kind" class="max-md:hidden" :options="kinds" :label="$t('entries.direction')" />
      <SegmentedControl v-model="compare" :options="compares" :label="$t('highlights.compare')" />
      <CurrencySwitch :available="currencies" />
      <button v-if="isFiltered" class="w-fit text-[15px] whitespace-nowrap text-plum-ink md:ml-auto" @click="reset">
        {{ $t('insights.reset') }}
      </button>
    </div>
    <ErrorState
      v-if="isBroken"
      :title="$t('insights.error')"
      :note="$t('insights.errorNote')"
      ghost="charts"
      @retry="load"
    />
    <template v-else-if="chart && focus && before">
      <SpanSummary
        :class="isFocusLoading ? 'refreshing' : ''"
        :focus-name="focusName"
        :focus-range="focusRange"
        :categories="focus.categories"
        :before-name="beforeName"
        :before-categories="before.categories"
        :highlights="highlights"
        :direction="directionShown"
        :currency="currency"
        :today="today"
        :is-business="isBusiness"
      />
      <SpanChart
        v-model:selected="picked"
        :totals="chart.periods"
        :class="spanChart.isLoading.value ? 'refreshing' : ''"
        :periods="spanChart.periods.value"
        :grain="spanChart.grain.value"
        :grain-asked="grain"
        :kind="kind"
        :kinds="kinds"
        :currency="currency"
        :today-period="chartTodayPeriod"
        :year-ago="yearAgoChart?.periods"
        @pick-grain="pickGrain"
      />
      <SpanCategories
        v-model:hidden="hidden"
        :categories="focus.categories"
        :before-categories="before.categories"
        :direction="directionShown"
        :kind="kind"
        :currency="currency"
        :focus-name="focusName"
        :focus-short="focusShort"
        :compare-label="compareLabel"
        :is-busy="isFocusLoading"
      />
      <div
        v-if="highlights"
        :class="isFocusLoading ? 'refreshing' : ''"
        class="grid items-start gap-8 lg:grid-cols-2 lg:gap-11"
      >
        <section class="flex flex-col gap-2" data-test="biggest">
          <SectionHead :title="$t(`highlights.biggestTitle.${directionShown}`)"
            ><RouterLink to="/entries">{{ $t('common.viewAll') }}</RouterLink></SectionHead
          >
          <EntryRows :entries="biggest" />
        </section>
        <SpanWeekdays
          :weekdays="highlights.weekdays"
          :direction="directionShown"
          :currency="currency"
          :days="daysSoFar(focusRange, today)"
          :is-business="isBusiness"
        />
      </div>
      <UncategorisedNote :count="uncategorisedIn(highlights?.counts ?? [])" />
      <span class="text-[13px] text-muted max-md:hidden">{{ $t('insights.hint') }}</span>
    </template>
    <template v-else>
      <SpanSummary
        :focus-name="focusName"
        :focus-range="focusRange"
        :categories="[]"
        :before-name="beforeName"
        :before-categories="[]"
        :highlights="null"
        :direction="directionShown"
        :currency="currency"
        :today="today"
        :is-business="isBusiness"
        is-loading
      />
      <LoadingBlock kind="bars" />
      <LoadingBlock kind="donut" size="lg" />
    </template>
  </div>
</template>
