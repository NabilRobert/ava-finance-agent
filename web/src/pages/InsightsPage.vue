<script setup lang="ts">
// Trends: money per month for six or twelve months (spending, income or both), and the
// picked month by category, compared with the month before it.
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { colorOf, totalsByCategory } from '@/lib/categories'
import { average, monthsFrom, seriesFor } from '@/lib/chart'
import { monthName } from '@/lib/dates'
import { loadEntries, loadMonthly, type MonthlyTotals } from '@/lib/entries'
import { formatCompact } from '@/lib/money'
import { addMonths, currentMonth } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { session } from '@/lib/session'
import type { Entry } from '@/lib/types'
import CategoryDonut from '@/components/CategoryDonut.vue'
import ErrorState from '@/components/ErrorState.vue'
import CategoryTable from '@/components/insights/CategoryTable.vue'
import LoadingBlock from '@/components/LoadingBlock.vue'
import MonthBars from '@/components/MonthBars.vue'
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

const months = computed(() => monthsFrom(addMonths(thisMonth, 1 - span.value), span.value))
const directionShown = computed<Entry['direction']>(() => (kind.value === 'income' ? 'income' : 'spending'))
const series = computed(() => {
  const totals = monthly.value?.months ?? []
  const spending = { values: seriesFor(totals, months.value, 'spending'), color: 'var(--chart)' }
  const income = { values: seriesFor(totals, months.value, 'income'), color: 'var(--color-teal)' }
  if (kind.value === 'both') return [spending, income]
  return [kind.value === 'income' ? income : spending]
})
const firstValues = computed(() => series.value[0]?.values ?? [])
const summary = computed(() => {
  const total = firstValues.value.reduce((sum, value) => sum + value, 0)
  return t('insights.total', { amount: formatCompact(total), avg: formatCompact(average(firstValues.value)) })
})
const totals = computed(() => totalsByCategory(picked.value, directionShown.value))
const previous = computed(() => totalsByCategory(before.value, directionShown.value))
const pickedName = computed(() => monthName(locale.value as Lang, selected.value))
const isFiltered = computed(
  () =>
    span.value !== MOST_MONTHS || kind.value !== 'spending' || selected.value !== thisMonth || hidden.value.size > 0,
)
const spans = computed(() => [
  { value: 6 as const, label: t('insights.months6') },
  { value: 12 as const, label: t('insights.months12') },
])
const kinds = computed(() => [
  { value: 'spending' as Kind, label: t('common.spending') },
  { value: 'income' as Kind, label: t('common.income') },
  { value: 'both' as Kind, label: t('common.both') },
])

async function loadMonth(): Promise<void> {
  isMonthLoading.value = true
  try {
    const [now, then] = await Promise.all([
      loadEntries(session.businessId, selected.value, directionShown.value),
      loadEntries(session.businessId, addMonths(selected.value, -1), directionShown.value),
    ])
    picked.value = now.entries
    before.value = then.entries
  } finally {
    isMonthLoading.value = false
  }
}

async function load(): Promise<void> {
  try {
    monthly.value = await loadMonthly(session.businessId, MOST_MONTHS)
    await loadMonth()
    isBroken.value = false
  } catch {
    isBroken.value = true
  }
}

function toggle(label: string): void {
  const next = new Set(hidden.value)
  if (next.has(label)) next.delete(label)
  else next.add(label)
  hidden.value = next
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
    <div class="flex flex-wrap items-center gap-3">
      <SegmentedControl v-model="span" :options="spans" :label="$t('home.period')" />
      <SegmentedControl v-model="kind" :options="kinds" :label="$t('entries.direction')" />
      <button v-if="isFiltered" class="text-[15px] whitespace-nowrap text-plum-ink md:ml-auto" @click="reset">
        {{ $t('insights.reset') }}
      </button>
    </div>
    <ErrorState v-if="isBroken" :title="$t('insights.error')" :note="$t('insights.errorNote')" @retry="load" />
    <template v-else-if="monthly">
      <div v-if="totals.size" class="flex flex-wrap items-center gap-2">
        <span class="mr-1 text-sm text-muted">{{ $t('common.category') }}</span>
        <button
          v-for="[label] in totals"
          :key="label"
          class="flex h-[34px] items-center gap-[7px] rounded-xs border px-3 text-sm"
          :class="hidden.has(label) ? 'border-line text-muted line-through' : 'border-ink bg-card'"
          :aria-pressed="!hidden.has(label)"
          @click="toggle(label)"
        >
          <span
            class="size-[9px] rounded-xs"
            :style="{ background: colorOf(label), opacity: hidden.has(label) ? 0.4 : 1 }"
          />{{ label }}
        </button>
      </div>
      <section class="flex flex-col gap-2.5">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <h2 class="m-0 text-[22px] font-semibold md:text-2xl">
            {{ $t('insights.perMonth', { kind: kinds.find((k) => k.value === kind)?.label }) }}
          </h2>
          <span class="text-[15px] text-muted">{{ summary }}</span>
        </div>
        <MonthBars
          v-model:selected="selected"
          :months="months"
          :series="series"
          :average="average(firstValues)"
          show-values
          tall
        />
      </section>
      <LoadingBlock v-if="isMonthLoading" kind="donut" class="pt-1.5" />
      <section v-else class="grid items-start gap-6 pt-1.5 md:grid-cols-[200px_minmax(0,1fr)] md:gap-9">
        <CategoryDonut
          v-model:hidden="hidden"
          class="justify-self-center"
          :totals="totals"
          :center-label="pickedName"
          size="lg"
          bare
        />
        <CategoryTable v-model:hidden="hidden" :totals="totals" :previous="previous" :month-name="pickedName" />
      </section>
      <span class="text-[13px] text-muted">{{ $t('insights.hint') }}</span>
    </template>
    <template v-else>
      <LoadingBlock kind="bars" />
      <LoadingBlock kind="donut" />
    </template>
  </div>
</template>
