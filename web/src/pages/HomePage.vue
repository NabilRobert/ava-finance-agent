<script setup lang="ts">
// Home: the chosen period on the month card, shortcuts, the newest entries, where the
// money went, and the last twelve months. Before the first entry, a welcome instead.
// In a business's view the card shows profit, turnover, costs and margin. On a phone the
// design's order is period, card, shortcuts, donut, newest, with no year chart. Totals and
// charts show one currency at a time, rupiah or yen, picked on the Rp / ¥ switch (D39).
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { totalsByCategory } from '@/lib/categories'
import { currenciesIn, shownCurrency } from '@/lib/currency'
import { loadMonthly, loadRange, type MonthlyTotals } from '@/lib/entries'
import { failureMessage } from '@/lib/failure'
import { monthName, monthSpan, rangeLabel } from '@/lib/dates'
import { addMonths, currentMonth, periodRange, sameDaysLastMonth, type Period } from '@/lib/month'
import { session, usableBusinesses } from '@/lib/session'
import type { EntryList } from '@/lib/types'
import CategoryDonut from '@/components/CategoryDonut.vue'
import CurrencySwitch from '@/components/CurrencySwitch.vue'
import EntryRows from '@/components/EntryRows.vue'
import ErrorState from '@/components/ErrorState.vue'
import BusinessCard from '@/components/home/BusinessCard.vue'
import BusinessDays from '@/components/home/BusinessDays.vue'
import HomeEmpty from '@/components/home/HomeEmpty.vue'
import HomeShortcuts from '@/components/home/HomeShortcuts.vue'
import HomeYear from '@/components/home/HomeYear.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import MonthCard from '@/components/MonthCard.vue'
import SectionHead from '@/components/SectionHead.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

const RECENT_COUNT = 3
const MONTHS_SHOWN = 12
const PERIODS: Period[] = ['month', 'last', 'quarter']

const { t, locale } = useI18n()
const period = ref<Period>('month') // the period picked on the switch
const shownPeriod = ref<Period>('month') // the period the card and lists show: the last one loaded
const isPeriodLoading = ref(false)
const list = ref<EntryList | null>(null)
const monthly = ref<MonthlyTotals | null>(null)
const lastMonthSoFar = ref<Record<string, number>>({}) // spending per currency
const hidden = ref(new Set<string>())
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
const cardLabel = computed(() =>
  shownPeriod.value === 'month'
    ? t('home.leftMonth', { month: periodWords.value })
    : t('home.leftShort', { month: periodWords.value }),
)
const isBusiness = computed(() => usableBusinesses().some((b) => b.business_id === session.businessId))
// Last month's profit, for the business card's change; only this month compares.
const lastProfit = computed(() => {
  if (shownPeriod.value !== 'month' || !monthly.value) return null
  const previous = addMonths(currentMonth(), -1)
  const totalOf = (direction: string): number =>
    monthly.value?.months.find((m) => m.month === previous && m.direction === direction)?.total_minor ?? 0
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
  <div
    v-else
    :aria-busy="isPeriodLoading"
    class="grid gap-5 md:gap-8 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-x-11 lg:gap-y-5"
  >
    <div class="flex flex-wrap items-center gap-3.5 lg:col-span-2">
      <SegmentedControl
        v-model="period"
        class="md:hidden"
        :options="periodOptions"
        :label="$t('home.period')"
        stretch
        dense
      />
      <SegmentedControl v-model="period" class="max-md:hidden" :options="periodOptions" :label="$t('home.period')" />
      <span class="text-[15px] text-muted max-md:hidden">{{ rangeText }}</span>
      <CurrencySwitch class="md:ml-auto" :available="currencies" />
    </div>
    <div class="flex flex-col gap-8 max-md:contents">
      <template v-if="list">
        <BusinessCard
          v-if="isBusiness"
          class="max-md:order-1"
          :class="fade"
          :label="$t('home.business.label', { month: periodWords })"
          :previous-name="monthName(lang, addMonths(currentMonth(), -1))"
          :income="earned"
          :spending="spent"
          :last-profit="lastProfit"
        />
        <MonthCard
          v-else
          class="max-md:order-1"
          :class="fade"
          :label="cardLabel"
          :short-label="$t('home.leftShort', { month: periodWords })"
          :spent="spent"
          :earned="earned"
          :currency="currency"
        />
      </template>
      <LoadingBlock v-else class="max-md:order-1" kind="card" />
      <HomeShortcuts class="max-md:order-2" :is-business="isBusiness" />
      <section class="flex flex-col gap-2 max-md:order-4">
        <SectionHead :title="$t('home.latest')"
          ><RouterLink to="/entries">{{ $t('common.viewAll') }}</RouterLink></SectionHead
        >
        <EntryRows v-if="list" :class="fade" :entries="list.entries.slice(0, RECENT_COUNT)" />
        <LoadingBlock v-else kind="rows" :rows="RECENT_COUNT" />
      </section>
      <section v-if="isBusiness && uncategorised" class="flex flex-col gap-2 max-md:order-5">
        <SectionHead :title="$t('home.business.check')" />
        <RouterLink
          to="/entries"
          class="flex items-center justify-between border-b border-line py-2.5 text-ink no-underline"
        >
          {{ $t('home.business.uncategorised', { n: uncategorised }) }}
          <span class="text-[15px] text-plum-ink">{{ $t('home.business.look') }}</span>
        </RouterLink>
      </section>
    </div>
    <div class="flex flex-col gap-7 max-md:contents">
      <section class="flex flex-col gap-3.5 max-md:order-3">
        <SectionHead class="max-md:hidden" :title="$t('home.whereMoney')">
          <button v-if="hidden.size" class="text-plum-ink" @click="hidden = new Set()">{{ $t('home.showAll') }}</button>
        </SectionHead>
        <template v-if="list">
          <CategoryDonut
            v-model:hidden="hidden"
            class="max-md:hidden"
            :class="fade"
            :totals="byCategory"
            :center-label="donutLabel"
            :currency="currency"
          />
          <CategoryDonut
            v-model:hidden="hidden"
            class="md:hidden"
            :class="fade"
            :totals="byCategory"
            :center-label="donutLabel"
            :currency="currency"
            compact
          />
          <RouterLink to="/insights" class="w-fit text-[15px] md:hidden">{{ $t('home.allCategories') }}</RouterLink>
        </template>
        <LoadingBlock v-else kind="donut" />
      </section>
      <BusinessDays v-if="isBusiness && session.businessId" class="max-md:hidden" :business-id="session.businessId" />
      <HomeYear
        v-if="monthly"
        class="max-md:hidden"
        :monthly="monthly"
        :last-month-so-far="lastMonthSoFar[currency] ?? 0"
        :currency="currency"
      />
      <section v-else class="flex flex-col gap-3 border-t border-line pt-5 max-md:hidden">
        <SectionHead :title="$t('home.last12')" />
        <p v-if="isHistoryBroken" class="m-0 text-[15px] text-muted" role="alert">
          {{ $t('common.unreachable') }}
          <button class="text-plum-ink" @click="loadHistory">{{ $t('common.retry') }}</button>
        </p>
        <LoadingBlock v-else kind="bars" />
      </section>
    </div>
  </div>
</template>
