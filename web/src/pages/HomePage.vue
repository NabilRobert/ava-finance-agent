<script setup lang="ts">
// Home: the chosen period on the month card, shortcuts, the newest entries by day, where the
// money went, the last twelve months and this month's pace (board Desktop). Before the first
// entry, a welcome instead. In a business's view the card shows profit, turnover, costs and
// margin. On a phone (boards Main, BusinessHome) the brand header leads: personal shows
// what's left this month (or spent, or income) with the income and spending tiles and the
// nudge to Wawasan, then the newest entries; a business shows the period switch and its card in the header, then
// the shortcuts and the newest entries. Totals and charts show one currency at a time,
// rupiah or yen, picked on the Rp / ¥ switch (D39).
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { CardFigure } from '@/lib/cardFigure'
import { totalsByCategory } from '@/lib/categories'
import { currenciesIn, shownCurrency } from '@/lib/currency'
import { loadMonthly, loadRange, type MonthlyTotals } from '@/lib/entries'
import { emailSiteKeyOf } from '@/lib/emailSignin'
import { failureMessage } from '@/lib/failure'
import { percentChange } from '@/lib/highlights'
import { monthName, monthSpan, rangeLabel } from '@/lib/dates'
import { addMonths, currentMonth, periodRange, sameDaysLastMonth, type Period } from '@/lib/month'
import { session, usableBusinesses } from '@/lib/session'
import type { EntryList } from '@/lib/types'
import CategoryDonut from '@/components/categories/CategoryDonut.vue'
import CurrencySwitch from '@/components/ui/CurrencySwitch.vue'
import EntryRows from '@/components/entries/EntryRows.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import AddEmailCard from '@/components/home/AddEmailCard.vue'
import BusinessCard from '@/components/home/BusinessCard.vue'
import BusinessDays from '@/components/home/BusinessDays.vue'
import HomeEmpty from '@/components/home/HomeEmpty.vue'
import HomeHero from '@/components/home/HomeHero.vue'
import HomePace from '@/components/home/HomePace.vue'
import ChartsToggle from '@/components/home/ChartsToggle.vue'
import { saveChartsHidden, savedChartsHidden } from '@/lib/preferences'
import HomePhoneTop from '@/components/home/HomePhoneTop.vue'
import HomeShortcuts from '@/components/home/HomeShortcuts.vue'
import InsightNudge from '@/components/home/InsightNudge.vue'
import HomeYear from '@/components/home/HomeYear.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import MonthCard from '@/components/insights/MonthCard.vue'
import SectionHead from '@/components/ui/SectionHead.vue'
import SegmentedControl from '@/components/ui/SegmentedControl.vue'
import UncategorisedNote from '@/components/categories/UncategorisedNote.vue'

const RECENT_COUNT = 3 // the newest entries shown; the boards show three
const MONTHS_SHOWN = 12
const PERIODS: Period[] = ['month', 'last', 'quarter']

const { t, locale } = useI18n()
const period = ref<Period>('month') // the period picked on the switch
const shownPeriod = ref<Period>('month') // the period the card and lists show: the last one loaded
const isPeriodLoading = ref(false)
const cardFigure = ref<CardFigure>('net') // the big number at every width: Total, spent or income
const list = ref<EntryList | null>(null)
const monthly = ref<MonthlyTotals | null>(null)
const lastMonthSoFar = ref<Record<string, number>>({}) // spending per currency
const hidden = ref(new Set<string>())
const isChartsHidden = ref(savedChartsHidden()) // the charts button, kept in this browser
watch(isChartsHidden, saveChartsHidden)
// The two columns stay while the charts fold away and open before they come back, so a
// leaving chart doesn't jump to the full width mid-animation (motion.css: charts-fold).
const hasChartColumn = ref(!isChartsHidden.value)
const problem = ref('')
const isHistoryBroken = ref(false) // the year chart failed; the rest of Home still shows

const range = computed(() => periodRange(period.value))
const lang = computed(() => locale.value)
const rangeText = computed(() => rangeLabel(lang.value, range.value.date_from, range.value.date_to))
// The months the period covers, as the card names them: "Desember", "November", "Okt–Des".
const periodWords = computed(() => {
  const now = currentMonth()
  if (shownPeriod.value === 'last') return monthName(lang.value, addMonths(now, -1))
  if (shownPeriod.value === 'quarter') return monthSpan(lang.value, addMonths(now, -2), now)
  return monthName(lang.value, now)
})
const isBusiness = computed(() => usableBusinesses().some((b) => b.business_id === session.businessId))
// Last month's profit, for the business card's change; only this month compares.
const lastProfit = computed(() => {
  if (shownPeriod.value !== 'month' || !monthly.value) return null
  const previous = addMonths(currentMonth(), -1)
  const totalOf = (direction: string): number =>
    monthly.value?.months.find(
      (m) => m.month === previous && m.direction === direction && m.currency === currency.value,
    )?.total_minor ?? 0
  return totalOf('income') - totalOf('spending')
})
const uncategorised = computed(
  () => (list.value?.entries ?? []).filter((e) => e.direction === 'spending' && !e.category).length,
)
const periodOptions = computed(() => PERIODS.map((value) => ({ value, label: t(`home.periods.${value}`) })))
const totals = computed(() => list.value?.totals_minor_units ?? {})
const currencies = computed(() => currenciesIn(totals.value, monthly.value?.months))
const currency = computed(() => shownCurrency(currencies.value))
const spent = computed(() => totals.value.spending?.[currency.value] ?? 0)
const earned = computed(() => totals.value.income?.[currency.value] ?? 0)
const byCategory = computed(() => totalsByCategory(list.value?.entries ?? [], 'spending', currency.value))
// This month's spending so far against the same days of last month, for the phone header.
const soFarChange = computed(() => {
  if (shownPeriod.value !== 'month' || !spent.value) return null
  return percentChange(spent.value, lastMonthSoFar.value[currency.value] ?? 0)
})
const names = computed(() => ({
  month: monthName(lang.value, currentMonth()),
  previous: monthName(lang.value, addMonths(currentMonth(), -1)),
}))
const donutLabel = computed(() => (hidden.value.size ? t('home.selected') : t('common.out')))
const isNew = computed(() => list.value !== null && !list.value.entries.length && shownPeriod.value === 'month')
// While another period loads, the shown one stays, faded, rather than dropping to
// placeholders and jumping back: the placeholders are for a first visit or a new scope.
const fade = computed(() => (isPeriodLoading.value && list.value ? 'refreshing' : ''))

let periodRequest = 0 // when switches overlap, only the newest one's answer is shown

// keepShown: a switch of period keeps the shown one up until the new one arrives.
async function loadPeriod(keepShown: boolean): Promise<void> {
  const asked = period.value
  const request = ++periodRequest
  if (!keepShown) list.value = null
  isPeriodLoading.value = true
  try {
    const loaded = await loadRange(session.businessId, periodRange(asked))
    if (request !== periodRequest) return
    list.value = loaded
    shownPeriod.value = asked
    problem.value = ''
  } catch (error) {
    if (request !== periodRequest) return
    list.value = null
    problem.value = failureMessage(error)
  } finally {
    if (request === periodRequest) isPeriodLoading.value = false
  }
}

async function loadHistory(): Promise<void> {
  try {
    const [months, lastMonth] = await Promise.all([
      loadMonthly(session.businessId, MONTHS_SHOWN),
      loadRange(session.businessId, sameDaysLastMonth(), 'spending'),
    ])
    monthly.value = months
    lastMonthSoFar.value = lastMonth.totals_minor_units.spending ?? {}
    isHistoryBroken.value = false
  } catch {
    isHistoryBroken.value = true
  }
}

const loadAll = (): Promise<unknown> => Promise.all([loadPeriod(false), loadHistory()])

onMounted(loadAll)
watch(period, () => loadPeriod(true))
watch(() => session.businessId, loadAll)
</script>

<template>
  <ErrorState v-if="problem && !list" :title="$t('home.error')" :note="problem" @retry="loadAll" />
  <HomeEmpty v-else-if="isNew" />
  <div v-else :aria-busy="isPeriodLoading" class="flex flex-col gap-5 md:gap-6">
    <template v-if="!isBusiness">
      <HomePhoneTop
        v-model:figure="cardFigure"
        class="md:hidden"
        :class="fade"
        :name="session.me?.display_name ?? null"
        :month-name="names.month"
        :previous-name="names.previous"
        :spent="spent"
        :earned="earned"
        :currency="currency"
        :change="soFarChange"
        :is-loading="!list"
        :is-frozen="session.me?.is_frozen === true"
      />
    </template>
    <HomeHero v-else class="-mx-5 -mt-4 md:hidden" :name="session.me?.display_name ?? null" is-business>
      <SegmentedControl v-model="period" :options="periodOptions" :label="$t('home.period')" stretch dense on-brand />
      <BusinessCard
        :class="fade"
        :label="$t('home.business.label', { month: periodWords })"
        :previous-name="names.previous"
        :income="earned"
        :spending="spent"
        :last-profit="lastProfit"
        :currency="currency"
        :is-loading="!list"
        bare
      />
    </HomeHero>
    <!-- On a phone only the charts button and the Rp / ¥ switch (for someone with both) are here. -->
    <div class="flex flex-wrap items-center gap-3.5">
      <SegmentedControl v-model="period" class="max-md:hidden" :options="periodOptions" :label="$t('home.period')" />
      <span class="text-[15px] text-muted max-md:hidden">{{ rangeText }}</span>
      <ChartsToggle v-model="isChartsHidden" class="ml-auto" />
      <CurrencySwitch :available="currencies" />
    </div>
    <!-- grid-cols-1: a phone's single column stays the screen's width (as in HomeEmpty). -->
    <div
      class="grid grid-cols-1 items-start gap-5 md:gap-6 lg:gap-x-10"
      :class="hasChartColumn ? 'lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]' : ''"
    >
      <div class="flex flex-col gap-5 md:gap-6">
        <BusinessCard
          v-if="isBusiness"
          class="max-md:hidden"
          :class="fade"
          :label="$t('home.business.label', { month: periodWords })"
          :previous-name="names.previous"
          :income="earned"
          :spending="spent"
          :last-profit="lastProfit"
          :currency="currency"
          :is-loading="!list"
        />
        <MonthCard
          v-else
          v-model:figure="cardFigure"
          class="max-md:hidden"
          :class="fade"
          :month="periodWords"
          :spent="spent"
          :earned="earned"
          :currency="currency"
          show-shares
          large
          :is-loading="!list"
        />
        <HomeShortcuts
          :class="isBusiness ? '' : 'max-md:hidden'"
          :is-business="isBusiness"
          :is-frozen="session.me?.is_frozen === true"
        />
        <AddEmailCard v-if="!isBusiness" :is-email-on="emailSiteKeyOf(session.me) !== null" />
        <InsightNudge v-if="isBusiness" class="md:hidden" :has-news="soFarChange !== null" />
        <Transition name="charts-fold">
          <BusinessDays v-if="isBusiness && session.businessId && !isChartsHidden" :business-id="session.businessId" />
        </Transition>
        <section class="flex flex-col md:card md:px-6 md:pt-5 md:pb-2">
          <SectionHead :title="$t('home.latest')"
            ><RouterLink to="/entries">{{ $t('common.viewAll') }}</RouterLink></SectionHead
          >
          <EntryRows v-if="list" :class="fade" :entries="list.entries.slice(0, RECENT_COUNT)" by-day />
          <LoadingBlock v-else kind="rows" :rows="RECENT_COUNT" />
        </section>
        <UncategorisedNote v-if="isBusiness" class="md:hidden" :count="uncategorised" band />
        <UncategorisedNote v-if="isBusiness" class="max-md:hidden" :count="uncategorised" />
      </div>
      <Transition name="charts-fold" @before-enter="hasChartColumn = true" @after-leave="hasChartColumn = false">
        <div v-if="!isChartsHidden" class="flex flex-col gap-5 md:gap-6" data-test="home-charts">
          <section class="card flex flex-col gap-4 px-6 py-[22px]">
            <SectionHead :title="$t('home.whereMoney')">
              <button v-if="hidden.size" class="text-plum-ink" @click="hidden = new Set()">
                {{ $t('home.showAll') }}
              </button>
            </SectionHead>
            <CategoryDonut
              v-if="list"
              v-model:hidden="hidden"
              tone="neg"
              :class="fade"
              :totals="byCategory"
              :center-label="donutLabel"
              :currency="currency"
            />
            <LoadingBlock v-else kind="donut" />
          </section>
          <HomeYear
            v-if="monthly"
            :monthly="monthly"
            :last-month-so-far="lastMonthSoFar[currency] ?? 0"
            :currency="currency"
          />
          <section v-else class="card flex flex-col gap-3 px-6 py-[22px]">
            <SectionHead :title="$t('home.last12')" />
            <p v-if="isHistoryBroken" class="m-0 text-[15px] text-muted" role="alert">
              {{ $t('common.unreachable') }}
              <button class="text-plum-ink" @click="loadHistory">{{ $t('common.retry') }}</button>
            </p>
            <LoadingBlock v-else kind="bars" />
          </section>
        </div>
      </Transition>
    </div>
    <Transition name="charts-fold">
      <HomePace v-if="!isChartsHidden" :business-id="session.businessId" :currency="currency" />
    </Transition>
  </div>
</template>
