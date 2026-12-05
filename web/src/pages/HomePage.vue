<script setup lang="ts">
// Home: the chosen period on the month card, shortcuts, the newest entries, where the
// money went, and the last twelve months. Before the first entry, a welcome instead.
import { ChartColumn, MessageSquare, Plus } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { totalsByCategory } from '@/lib/categories'
import { loadMonthly, loadRange, type MonthlyTotals } from '@/lib/entries'
import { failureMessage } from '@/lib/failure'
import { periodRange, sameDaysLastMonth, shortDate, type Period } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { session } from '@/lib/session'
import type { EntryList } from '@/lib/types'
import CategoryDonut from '@/components/CategoryDonut.vue'
import EntryRows from '@/components/EntryRows.vue'
import ErrorState from '@/components/ErrorState.vue'
import HomeEmpty from '@/components/home/HomeEmpty.vue'
import HomeYear from '@/components/home/HomeYear.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import MonthCard from '@/components/MonthCard.vue'
import SectionHead from '@/components/SectionHead.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

const RECENT_COUNT = 5
const MONTHS_SHOWN = 12
const PERIODS: Period[] = ['month', 'last', 'quarter']

const { t, locale } = useI18n()
const period = ref<Period>('month')
const list = ref<EntryList | null>(null)
const monthly = ref<MonthlyTotals | null>(null)
const lastMonthSoFar = ref(0)
const hidden = ref(new Set<string>())
const problem = ref('')
const isHistoryBroken = ref(false) // the year chart failed; the rest of Home still shows

const range = computed(() => periodRange(period.value))
const rangeText = computed(() => {
  const lang = locale.value as Lang
  return `${shortDate(range.value.date_from, lang)} – ${shortDate(range.value.date_to, lang)}`
})
const periodOptions = computed(() => PERIODS.map((value) => ({ value, label: t(`home.periods.${value}`) })))
const totals = computed(() => list.value?.totals_minor_units ?? {})
const spent = computed(() => totals.value.spending?.IDR ?? 0)
const earned = computed(() => totals.value.income?.IDR ?? 0)
const byCategory = computed(() => totalsByCategory(list.value?.entries ?? []))
const isNew = computed(() => list.value !== null && !list.value.entries.length && period.value === 'month')

async function loadPeriod(): Promise<void> {
  list.value = null // the placeholders show while the new period loads
  try {
    list.value = await loadRange(session.businessId, range.value)
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  }
}

async function loadHistory(): Promise<void> {
  try {
    const [months, lastMonth] = await Promise.all([
      loadMonthly(session.businessId, MONTHS_SHOWN),
      loadRange(session.businessId, sameDaysLastMonth(), 'spending'),
    ])
    monthly.value = months
    lastMonthSoFar.value = lastMonth.totals_minor_units.spending?.IDR ?? 0
    isHistoryBroken.value = false
  } catch {
    isHistoryBroken.value = true
  }
}

const loadAll = (): Promise<unknown> => Promise.all([loadPeriod(), loadHistory()])

onMounted(loadAll)
watch(period, loadPeriod)
watch(() => session.businessId, loadAll)
</script>

<template>
  <ErrorState v-if="problem && !list" :title="$t('home.error')" :note="problem" @retry="loadAll" />
  <HomeEmpty v-else-if="isNew" />
  <div v-else class="grid gap-8 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] lg:gap-x-11 lg:gap-y-5">
    <div class="flex flex-wrap items-center gap-3.5 lg:col-span-2">
      <SegmentedControl v-model="period" :options="periodOptions" :label="$t('home.period')" />
      <span class="text-[15px] text-muted">{{ rangeText }}</span>
    </div>
    <div class="flex flex-col gap-8">
      <MonthCard
        v-if="list"
        :label="$t('home.left', { period: $t(`home.periods.${period}`) })"
        :spent="spent"
        :earned="earned"
      />
      <LoadingBlock v-else kind="card" />
      <nav class="grid grid-cols-2 gap-3 sm:flex sm:flex-wrap">
        <RouterLink to="/add" class="btn btn-plum col-span-2 no-underline"
          ><Plus class="size-[18px]" aria-hidden="true" />{{ $t('home.addEntry') }}</RouterLink
        >
        <RouterLink to="/ask" class="btn btn-quiet no-underline"
          ><MessageSquare class="size-[18px]" aria-hidden="true" />{{ $t('home.askAva') }}</RouterLink
        >
        <RouterLink to="/insights" class="btn btn-quiet no-underline"
          ><ChartColumn class="size-[18px]" aria-hidden="true" />{{ $t('nav.insights') }}</RouterLink
        >
      </nav>
      <section class="flex flex-col gap-2">
        <SectionHead :title="$t('home.latest')"
          ><RouterLink to="/entries">{{ $t('common.viewAll') }}</RouterLink></SectionHead
        >
        <EntryRows v-if="list" :entries="list.entries.slice(0, RECENT_COUNT)" />
        <LoadingBlock v-else kind="rows" />
      </section>
    </div>
    <div class="flex flex-col gap-7">
      <section class="flex flex-col gap-3.5">
        <SectionHead :title="$t('home.whereMoney')">
          <button v-if="hidden.size" class="text-plum-ink" @click="hidden = new Set()">{{ $t('home.showAll') }}</button>
        </SectionHead>
        <CategoryDonut v-if="list" v-model:hidden="hidden" :totals="byCategory" :center-label="$t('common.spending')" />
        <LoadingBlock v-else kind="donut" />
      </section>
      <HomeYear v-if="monthly" :monthly="monthly" :last-month-so-far="lastMonthSoFar" />
      <section v-else class="flex flex-col gap-3 border-t border-line pt-5">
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
