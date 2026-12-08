<script setup lang="ts">
// Trends over any span: money per day, month or year (spending, income or both), and by
// category for the whole span or the bar picked, compared with the span just before it.
// The span, picked on RangePicker (quick ranges, or dragging across a calendar), lives in
// the page's address. Yosan sums everything (GET /api/entries/totals). One currency at a
// time, picked on the Rp / ¥ switch (D39).
import type { Option } from '@/lib/options'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { categoryTotals, INCOME_CATEGORIES, SPENDING_CATEGORIES } from '@/lib/categories'
import { average, periodSeries } from '@/lib/chart'
import { currenciesIn, shownCurrency } from '@/lib/currency'
import { rangeLabel } from '@/lib/dates'
import {
  periodBounds,
  periodKey,
  periodLabel,
  periodsIn,
  periodTitle,
  presets,
  previousPeriod,
  previousRange,
  rangeFromQuery,
  rangeToQuery,
  sameRange,
  type DayRange,
  type Grain,
} from '@/lib/dateRange'
import { loadTotals } from '@/lib/entries'
import { formatCompact } from '@/lib/money'
import { localIsoDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { session } from '@/lib/session'
import type { Entry, RangeTotals } from '@/lib/types'
import CategoryDonut from '@/components/CategoryDonut.vue'
import CurrencySwitch from '@/components/CurrencySwitch.vue'
import ErrorState from '@/components/ErrorState.vue'
import CategoryTable from '@/components/insights/CategoryTable.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import PeriodBars, { type BarSeries } from '@/components/PeriodBars.vue'
import CategoryChips from '@/components/insights/CategoryChips.vue'
import RangePicker from '@/components/range/RangePicker.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

type Kind = Entry['direction'] | 'both'
const today = localIsoDate()
const DEFAULT_GRAIN: Grain = 'month'
const defaultRange = (): DayRange => presets(today, null).find((preset) => preset.key === 'last12')!.range

const { t, locale } = useI18n()
const router = useRouter() // absent in a bare mount: the span then lives only here
const fromAddress = rangeFromQuery(router?.currentRoute.value.query ?? {})
const range = ref<DayRange>(fromAddress?.range ?? defaultRange())
const grain = ref<Grain>(fromAddress?.grain ?? DEFAULT_GRAIN)
const kind = ref<Kind>('spending')
// The bar picked, or null for the whole span. It starts on today's period, as the
// month cards did, when today is in view.
const selected = ref<string | null>(null)
// The chart's v-model: '' while the whole span is in focus, so every bar stays clickable.
const picked = computed({
  get: () => selected.value ?? '',
  set: (period: string | undefined) => {
    selected.value = period || null
  },
})
const hidden = ref(new Set<string>())
const chart = ref<RangeTotals | null>(null)
const focus = ref<RangeTotals | null>(null)
const before = ref<RangeTotals | null>(null)
const isBroken = ref(false)
const isFocusLoading = ref(true)
let focusRequest = 0 // when picks overlap, only the newest one's answer is shown

const lang = computed(() => locale.value as Lang)
const periods = computed(() => periodsIn(range.value, grain.value))
const todayPeriod = computed(() => periodKey(today, grain.value))
const currencies = computed(() => currenciesIn({}, chart.value?.periods))
const currency = computed(() => shownCurrency(currencies.value))
const directionShown = computed<Entry['direction']>(() => (kind.value === 'income' ? 'income' : 'spending'))
// What the categories cover, and what they're compared with: the bar picked and the one
// before it, or the whole span and the same number of days before it.
const focusRange = computed(() => (selected.value ? periodBounds(selected.value, grain.value) : range.value))
const beforeRange = computed(() =>
  selected.value ? periodBounds(previousPeriod(selected.value, grain.value), grain.value) : previousRange(range.value),
)
// The design's colours: teal bars, the picked bar in the chart colour (spending) or the
// positive colour (income); shown together, income is mint.
const series = computed<BarSeries[]>(() => {
  const totals = chart.value?.periods ?? []
  const spending = {
    values: periodSeries(totals, periods.value, 'spending', currency.value),
    color: 'var(--color-teal)',
    accent: 'var(--chart)',
  }
  const income = {
    values: periodSeries(totals, periods.value, 'income', currency.value),
    color: 'var(--color-teal)',
    accent: 'var(--pos)',
  }
  if (kind.value === 'both') return [spending, { ...income, color: 'var(--color-mint)' }]
  return [kind.value === 'income' ? income : spending]
})
const firstValues = computed(() => series.value[0]?.values ?? [])
const seriesTotal = computed(() =>
  formatCompact(
    firstValues.value.reduce((sum, value) => sum + value, 0),
    currency.value,
  ),
)
const seriesAverage = computed(() => formatCompact(average(firstValues.value), currency.value))
const kindLabel = computed(() => kinds.value.find((k) => k.value === kind.value)?.label ?? '')
const chartTitle = computed(() =>
  kind.value === 'both'
    ? t(`insights.bothTitle.${grain.value}`)
    : t(`insights.perPeriod.${grain.value}`, { kind: kindLabel.value }),
)
const chipCategories = computed(() => (directionShown.value === 'income' ? INCOME_CATEGORIES : SPENDING_CATEGORIES))
const totals = computed(() => categoryTotals(focus.value?.categories ?? [], directionShown.value, currency.value))
const previous = computed(() => categoryTotals(before.value?.categories ?? [], directionShown.value, currency.value))
const focusName = computed(() =>
  selected.value
    ? periodTitle(selected.value, grain.value, lang.value)
    : rangeLabel(lang.value, range.value.from, range.value.to),
)
const focusShort = computed(() =>
  selected.value ? periodLabel(selected.value, grain.value, lang.value) : t('insights.wholeRange'),
)
const isFiltered = computed(
  () =>
    !sameRange(range.value, defaultRange()) ||
    grain.value !== DEFAULT_GRAIN ||
    kind.value !== 'spending' ||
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

function startingPick(): string | null {
  return periods.value.includes(todayPeriod.value) ? todayPeriod.value : null
}

async function loadFocus(): Promise<void> {
  const request = ++focusRequest
  isFocusLoading.value = true
  try {
    // Only the categories are read here, so one bar for the span is enough.
    const [now, then] = await Promise.all([
      loadTotals(session.businessId, focusRange.value, 'year'),
      loadTotals(session.businessId, beforeRange.value, 'year'),
    ])
    if (request !== focusRequest) return
    focus.value = now
    before.value = then
  } finally {
    if (request === focusRequest) isFocusLoading.value = false
  }
}

// The chart and the categories arrive together, so the page fills in one step; a new
// span starts again from the placeholders rather than showing the last one's figures.
async function load(): Promise<void> {
  chart.value = null
  focus.value = null
  try {
    const [totalsInRange] = await Promise.all([loadTotals(session.businessId, range.value, grain.value), loadFocus()])
    chart.value = totalsInRange
    isBroken.value = false
  } catch {
    isBroken.value = true
  }
}

function reset(): void {
  range.value = defaultRange()
  grain.value = DEFAULT_GRAIN
  kind.value = 'spending'
  hidden.value = new Set()
}

onMounted(() => {
  selected.value = startingPick()
  void load()
})
watch(() => session.businessId, load)
// A new span or grain: the address follows, the whole span is in focus, and it all loads.
watch([range, grain], () => {
  router?.replace({ query: rangeToQuery(range.value, grain.value) })
  selected.value = null
  void load()
})
watch([selected, directionShown], () => loadFocus().catch(() => (isBroken.value = true)))
</script>

<template>
  <div class="flex flex-col gap-[18px]">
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
      <CurrencySwitch :available="currencies" />
      <button v-if="isFiltered" class="w-fit text-[15px] whitespace-nowrap text-plum-ink md:ml-auto" @click="reset">
        {{ $t('insights.reset') }}
      </button>
    </div>
    <ErrorState v-if="isBroken" :title="$t('insights.error')" :note="$t('insights.errorNote')" ghost @retry="load" />
    <template v-else-if="chart">
      <CategoryChips v-model:hidden="hidden" class="max-md:hidden" :categories="chipCategories" />
      <section class="flex flex-col gap-2.5">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <h2 class="m-0 text-xl font-semibold md:text-2xl">
            <span class="md:hidden">{{ kind === 'both' ? $t('common.both') : kindLabel }}</span
            ><span class="max-md:hidden">{{ chartTitle }}</span>
          </h2>
          <span class="text-[15px] text-muted md:hidden">{{ $t('home.average', { amount: seriesAverage }) }}</span>
          <i18n-t keypath="insights.total" tag="span" class="text-[15px] text-muted max-md:hidden" scope="global">
            <template #amount
              ><b class="text-ink">{{ seriesTotal }}</b></template
            >
            <template #avg>{{ seriesAverage }}</template>
          </i18n-t>
        </div>
        <PeriodBars
          v-model:selected="picked"
          class="max-md:hidden"
          :periods="periods"
          :grain="grain"
          :accent="todayPeriod"
          :series="series"
          :currency="currency"
          show-values
          tall
        />
        <PeriodBars
          v-model:selected="picked"
          class="md:hidden"
          :periods="periods"
          :grain="grain"
          :accent="todayPeriod"
          :series="series"
          compact
        />
        <button
          v-if="selected"
          class="w-fit text-[15px] text-plum-ink"
          data-test="whole-range"
          @click="selected = null"
        >
          {{ $t('insights.wholeRange') }}
        </button>
      </section>
      <LoadingBlock v-if="!focus" kind="donut" size="lg" class="pt-1.5" />
      <section
        v-else
        :aria-busy="isFocusLoading"
        :class="isFocusLoading ? 'refreshing' : ''"
        class="grid items-start gap-6 pt-1.5 max-md:grid-cols-[110px_minmax(0,1fr)] max-md:items-center md:grid-cols-[200px_minmax(0,1fr)] md:gap-9"
      >
        <CategoryDonut
          v-model:hidden="hidden"
          class="justify-self-center max-md:hidden"
          :totals="totals"
          :center-label="focusName"
          :currency="currency"
          size="lg"
          bare
        />
        <CategoryDonut
          v-model:hidden="hidden"
          class="md:hidden"
          :totals="totals"
          :center-label="focusShort"
          :currency="currency"
          compact
          bare
        />
        <CategoryTable
          v-model:hidden="hidden"
          :totals="totals"
          :previous="previous"
          :period-name="focusName"
          :currency="currency"
        />
      </section>
      <span class="text-[13px] text-muted max-md:hidden">{{ $t('insights.hint') }}</span>
    </template>
    <template v-else>
      <LoadingBlock kind="bars" />
      <LoadingBlock kind="donut" size="lg" />
    </template>
  </div>
</template>
