<script setup lang="ts">
// Every entry, filtered by month, by spending or income, and by category, with receipts
// to attach. A ledger table on a desktop; a narrower table card on a phone.
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { SPENDING_CATEGORIES, INCOME_CATEGORIES, colorOf } from '@/lib/categories'
import { monthLabel, monthName, shortMonth } from '@/lib/dates'
import { loadEntries } from '@/lib/entries'
import { failureMessage } from '@/lib/failure'
import { formatMoney } from '@/lib/money'
import { currentMonth, recentMonths } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import { session } from '@/lib/session'
import type { Entry, EntryList } from '@/lib/types'
import EntryCards from '@/components/entries/EntryCards.vue'
import EntryTable from '@/components/entries/EntryTable.vue'
import PickerMenu from '@/components/PickerMenu.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'

type Direction = '' | Entry['direction']
const MONTHS_OFFERED = 12
const UNPLACED = 'Lainnya' // where entries without a category are counted (D31)

const { t, locale } = useI18n()
const month = ref(currentMonth()) // '' for every month
const direction = ref<Direction>('')
const category = ref('') // '' for every category
const list = ref<EntryList | null>(null)
const isLoading = ref(true)
const problem = ref('')
const lang = computed(() => locale.value as Lang)

const monthOptions = computed(() => [
  ...recentMonths(MONTHS_OFFERED).map((value) => ({ value, label: monthLabel(lang.value, value) })),
  { value: '', label: t('entries.allMonths') },
])
const monthShort = computed(() =>
  month.value ? `${shortMonth(lang.value, month.value)} ${month.value.slice(0, 4)}` : t('entries.allMonths'),
)
const categoryOptions = computed(() => [
  { value: '', label: t('common.allCategories') },
  ...[...SPENDING_CATEGORIES, ...INCOME_CATEGORIES].map((value) => ({ value, label: value, color: colorOf(value) })),
])
const directions = computed(() => [
  { value: 'spending' as Direction, label: t('common.spending'), short: t('common.out') },
  { value: 'income' as Direction, label: t('common.income'), short: t('common.in') },
  { value: '' as Direction, label: t('common.all'), short: t('common.all') },
])
const shortDirections = computed(() => directions.value.map(({ value, short }) => ({ value, label: short })))
const shown = computed(() => {
  const entries = list.value?.entries ?? []
  return category.value ? entries.filter((entry) => (entry.category ?? UNPLACED) === category.value) : entries
})
// The server's totals cover every entry, even past the 200 shown; a category filter is ours.
function totalOf(kind: Entry['direction']): number {
  if (!category.value) return list.value?.totals_minor_units[kind]?.IDR ?? 0
  const matching = shown.value.filter((entry) => entry.direction === kind && entry.currency === 'IDR')
  return matching.reduce((sum, entry) => sum + entry.amount_minor, 0)
}
const monthWords = computed(() => (month.value ? monthName(lang.value, month.value) : t('entries.allMonths')))

async function load(): Promise<void> {
  isLoading.value = true
  try {
    list.value = await loadEntries(session.businessId, month.value, direction.value)
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isLoading.value = false
  }
}

onMounted(load)
watch([() => session.businessId, month, direction], load)
</script>

<template>
  <div class="flex flex-col gap-3.5 md:gap-5">
    <div class="flex items-center gap-2 md:flex-wrap md:gap-4" :class="isLoading ? 'opacity-55' : ''">
      <PickerMenu
        v-model="month"
        class="max-md:hidden md:min-w-[200px]"
        :options="monthOptions"
        :label="$t('entries.month')"
      />
      <PickerMenu
        v-model="month"
        class="flex-1 md:hidden"
        :options="monthOptions"
        :label="$t('entries.month')"
        :short="monthShort"
      />
      <SegmentedControl
        v-model="direction"
        class="max-md:hidden"
        :options="directions"
        :label="$t('entries.direction')"
      />
      <SegmentedControl
        v-model="direction"
        class="md:hidden"
        dense
        :options="shortDirections"
        :label="$t('entries.direction')"
      />
      <PickerMenu v-model="category" class="max-md:hidden" :options="categoryOptions" :label="$t('common.category')" />
      <div
        v-if="list && !isLoading"
        class="flex gap-7 text-base whitespace-nowrap max-md:hidden md:ml-auto"
        data-test="totals"
      >
        <span class="text-muted">{{ $t('common.entriesCount', { n: shown.length }) }}</span>
        <span
          >{{ $t('common.out') }} <b>{{ formatMoney(totalOf('spending'), 'IDR') }}</b></span
        >
        <span
          >{{ $t('common.in') }} <b class="text-pos">+{{ formatMoney(totalOf('income'), 'IDR') }}</b></span
        >
      </div>
    </div>
    <span v-if="list && !isLoading" class="flex flex-wrap gap-x-3.5 text-sm whitespace-nowrap text-muted md:hidden">
      <span>{{ $t('common.entriesCount', { n: shown.length }) }}</span>
      <span
        >{{ $t('common.out') }} <span class="text-ink">{{ formatMoney(totalOf('spending'), 'IDR') }}</span></span
      >
      <span class="text-pos">+{{ formatMoney(totalOf('income'), 'IDR') }}</span>
    </span>
    <p v-if="isLoading" class="m-0 text-base text-muted italic" role="status">
      {{ $t('entries.loading', { month: monthWords }) }}
    </p>
    <p v-if="problem" class="m-0 text-neg" role="alert">{{ problem }}</p>
    <section v-if="!isLoading && list && !shown.length" class="flex flex-col items-start gap-2.5 py-2">
      <span class="text-[22px] font-semibold">{{ $t('entries.emptyTitle', { month: monthWords }) }}</span>
      <span class="text-base text-muted">{{ $t('entries.emptyNote') }} <i class="text-ink">“kopi 35rb”</i>.</span>
      <RouterLink to="/add" class="btn btn-plum no-underline">{{ $t('home.addEntry') }}</RouterLink>
    </section>
    <template v-else>
      <EntryTable class="max-md:hidden" :entries="shown" :business-id="session.businessId" :loading="isLoading" />
      <EntryCards class="md:hidden" :entries="shown" :business-id="session.businessId" :loading="isLoading" />
      <p v-if="list && !isLoading" class="m-0 text-sm text-muted">
        {{ $t('entries.showing', { n: shown.length })
        }}<template v-if="list.is_truncated"> · {{ $t('entries.capped') }}</template>
      </p>
    </template>
  </div>
</template>
