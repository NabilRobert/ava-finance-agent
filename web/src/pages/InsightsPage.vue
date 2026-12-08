<script setup lang="ts">
// Trends: money per month for six or twelve months (spending, income or both), and the
// picked month by category, compared with the month before it. One currency at a time,
// picked on the Rp / ¥ switch (D39).
import type { Option } from '@/lib/options'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { INCOME_CATEGORIES, SPENDING_CATEGORIES, totalsByCategory } from '@/lib/categories'
import { average, monthsFrom, seriesFor } from '@/lib/chart'
import { currenciesIn, shownCurrency } from '@/lib/currency'
import { monthLabel, monthName, shortMonth } from '@/lib/dates'
import { loadEntries, loadMonthly, type MonthlyTotals } from '@/lib/entries'
import { formatCompact } from '@/lib/money'
import { addMonths, currentMonth } from '@/lib/month'
import { session } from '@/lib/session'
import type { Entry } from '@/lib/types'
import CategoryDonut from '@/components/CategoryDonut.vue'
import CurrencySwitch from '@/components/CurrencySwitch.vue'
import ErrorState from '@/components/ErrorState.vue'
import CategoryTable from '@/components/insights/CategoryTable.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import MonthBars, { type BarSeries } from '@/components/MonthBars.vue'
import CategoryChips from '@/components/insights/CategoryChips.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

type Kind = Entry['direction'] | 'both'
const MOST_MONTHS = 12
const thisMonth = currentMonth()

const { t, locale } = useI18n()
const span = ref<6 | 12>(MOST_MONTHS)
const kind = ref<Kind>('spending')
const selected = ref(thisMonth)
const hidden = ref(new Set<string>())
const monthly = ref<MonthlyTotals | null>(null)
const picked = ref<Entry[]>([])
const before = ref<Entry[]>([])
const isBroken = ref(false)
const isMonthLoading = ref(true)
const hasMonth = ref(false) // a month has landed: later picks fade it instead of a placeholder
let monthRequest = 0 // when picks overlap, only the newest one's answer is shown

const months = computed(() => monthsFrom(addMonths(thisMonth, 1 - span.value), span.value))
const currencies = computed(() => currenciesIn({}, monthly.value?.months))
const currency = computed(() => shownCurrency(currencies.value))
const directionShown = computed<Entry['direction']>(() => (kind.value === 'income' ? 'income' : 'spending'))
// The design's colours: teal bars, the picked month in the chart colour (spending) or the
// positive colour (income); shown together, income is mint.
const series = computed<BarSeries[]>(() => {
  const totals = monthly.value?.months ?? []
  const spending = {
    values: seriesFor(totals, months.value, 'spending', currency.value),
    color: 'var(--color-teal)',
    accent: 'var(--chart)',
  }
  const income = {
    values: seriesFor(totals, months.value, 'income', currency.value),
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
  kind.value === 'both' ? t('insights.bothTitle') : t('insights.perMonth', { kind: kindLabel.value }),
)
const chipCategories = computed(() => (directionShown.value === 'income' ? INCOME_CATEGORIES : SPENDING_CATEGORIES))
const totals = computed(() => totalsByCategory(picked.value, directionShown.value, currency.value))
const previous = computed(() => totalsByCategory(before.value, directionShown.value, currency.value))
const pickedName = computed(() => monthName(locale.value, selected.value))
const pickedLabel = computed(() => monthLabel(locale.value, selected.value))
const pickedShort = computed(() => shortMonth(locale.value, selected.value))
const isFiltered = computed(
  () =>
    span.value !== MOST_MONTHS || kind.value !== 'spending' || selected.value !== thisMonth || hidden.value.size > 0,
)
const spans = computed(() => [
  { value: 6 as const, label: t('insights.months6') },
  { value: 12 as const, label: t('insights.months12') },
])
const spansShort = computed(() => [
  { value: 6 as const, label: t('insights.months6Short') },
  { value: 12 as const, label: t('insights.months12Short') },
])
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

async function loadMonth(): Promise<void> {
  const request = ++monthRequest
  isMonthLoading.value = true
  try {
    const [now, then] = await Promise.all([
      loadEntries(session.businessId, selected.value, directionShown.value),
      loadEntries(session.businessId, addMonths(selected.value, -1), directionShown.value),
    ])
    if (request !== monthRequest) return
    picked.value = now.entries
    before.value = then.entries
    hasMonth.value = true
  } finally {
    if (request === monthRequest) isMonthLoading.value = false
  }
}

// The chart and the picked month arrive together, so the page fills in one step; a new
// scope starts again from the placeholders rather than showing the last one's figures.
async function load(): Promise<void> {
  monthly.value = null
  hasMonth.value = false
  try {
    const [months] = await Promise.all([loadMonthly(session.businessId, MOST_MONTHS), loadMonth()])
    monthly.value = months
    isBroken.value = false
  } catch {
    isBroken.value = true
  }
}

function reset(): void {
  span.value = MOST_MONTHS
  kind.value = 'spending'
  selected.value = thisMonth
  hidden.value = new Set()
}

onMounted(load)
watch(() => session.businessId, load)
watch([selected, directionShown], () => loadMonth().catch(() => (isBroken.value = true)))
</script>

<template>
  <div class="flex flex-col gap-[18px]">
    <div class="flex flex-wrap items-center gap-3 max-md:flex-col max-md:items-stretch max-md:gap-2">
      <SegmentedControl
        v-model="span"
        class="md:hidden"
        :options="spansShort"
        :label="$t('home.period')"
        stretch
        dense
      />
      <SegmentedControl
        v-model="kind"
        class="md:hidden"
        :options="kindsShort"
        :label="$t('entries.direction')"
        stretch
        dense
      />
      <SegmentedControl v-model="span" class="max-md:hidden" :options="spans" :label="$t('home.period')" />
      <SegmentedControl v-model="kind" class="max-md:hidden" :options="kinds" :label="$t('entries.direction')" />
      <CurrencySwitch :available="currencies" />
      <button v-if="isFiltered" class="w-fit text-[15px] whitespace-nowrap text-plum-ink md:ml-auto" @click="reset">
        {{ $t('insights.reset') }}
      </button>
    </div>
    <ErrorState v-if="isBroken" :title="$t('insights.error')" :note="$t('insights.errorNote')" ghost @retry="load" />
    <template v-else-if="monthly">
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
        <MonthBars
          v-model:selected="selected"
          class="max-md:hidden"
          :months="months"
          :series="series"
          :currency="currency"
          show-values
          tall
        />
        <MonthBars v-model:selected="selected" class="md:hidden" :months="months" :series="series" compact />
      </section>
      <LoadingBlock v-if="!hasMonth" kind="donut" size="lg" class="pt-1.5" />
      <section
        v-else
        :aria-busy="isMonthLoading"
        :class="isMonthLoading ? 'refreshing' : ''"
        class="grid items-start gap-6 pt-1.5 max-md:grid-cols-[110px_minmax(0,1fr)] max-md:items-center md:grid-cols-[200px_minmax(0,1fr)] md:gap-9"
      >
        <CategoryDonut
          v-model:hidden="hidden"
          class="justify-self-center max-md:hidden"
          :totals="totals"
          :center-label="pickedLabel"
          :currency="currency"
          size="lg"
          bare
        />
        <CategoryDonut
          v-model:hidden="hidden"
          class="md:hidden"
          :totals="totals"
          :center-label="pickedShort"
          :currency="currency"
          compact
          bare
        />
        <CategoryTable
          v-model:hidden="hidden"
          :totals="totals"
          :previous="previous"
          :month-name="pickedName"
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
