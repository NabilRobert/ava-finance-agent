<script setup lang="ts">
// Every entry in a span (a month by default), filtered by spending or income, searched by
// name or category, and filtered by category and receipt in those columns' headers (boards
// Entries, DesktopEntries). A ledger table on a desktop, a sideways-
// scrolling table card on a phone. Any entry can be changed or deleted in the edit drawer,
// moved to another category, and its receipts viewed (D32). Each row shows its own
// currency; the totals show one, picked on the Rp / ¥ switch (D39).
import { ChevronsRight, Plus } from 'lucide-vue-next'
import { computed, defineAsyncComponent, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { currenciesIn, shownCurrency } from '@/lib/currency'
import { monthName, rangeLabel } from '@/lib/dates'
import { periodBounds, periodKey, sameRange, type DayRange } from '@/lib/dateRange'
import { NO_FILTERS, categoryOptions, inOrder, isFiltering, passes, type ColumnFilters } from '@/lib/columnFilters'
import { loadRange, loadTotals } from '@/lib/entries'
import { isSearching, matchesSearch } from '@/lib/entrySearch'
import { useSearchBadge, type Waiting } from '@/lib/searchBadge'
import { useSettled } from '@/lib/settled'
import { failureMessage } from '@/lib/failure'
import { currentMonth } from '@/lib/month'
import { useToday } from '@/lib/today'
import type { Lang } from '@/lib/preferences'
import { isPathOpen } from '@/lib/pages'
import { session } from '@/lib/session'
import type { Entry, EntryList } from '@/lib/types'
import EmptyState from '@/components/ui/EmptyState.vue'
import EntryCards from '@/components/entries/EntryCards.vue'
import EntryFilters, { type Direction, type EntryCounts } from '@/components/entries/EntryFilters.vue'
import EntryTable from '@/components/entries/EntryTable.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import SearchingBadge from '@/components/ui/SearchingBadge.vue'

// Loaded when first shown (opened on demand), so the page itself loads less.
const EntryDrawer = defineAsyncComponent(() => import('@/components/entries/EntryDrawer.vue'))
// Loaded when first shown (opened on demand), so the page itself loads less.
const ReceiptViewer = defineAsyncComponent(() => import('@/components/receipts/ReceiptViewer.vue'))

const { t, locale } = useI18n()
const today = useToday() // moves on at midnight, so a page left open can pick the new day
const range = ref<DayRange>(periodBounds(currentMonth(), 'month'))
const direction = ref<Direction>('')
const filters = ref<ColumnFilters>(NO_FILTERS) // the column headers' choices, as picked
// ...and as the rows use them, a moment after the last change (lib/settled.ts)
const { settled: appliedFilters, isWaiting: isFilterWaiting } = useSettled(filters)
const search = ref('') // what's searched (the box waits for typing to pause)
const isSearchWaiting = ref(false) // typed but not yet searched: the rows blur meanwhile
const firstDay = ref<string | null>(null) // the oldest entry's day, where "every month" starts
const list = ref<EntryList | null>(null)
const isLoading = ref(true)
const isRefreshing = ref(false) // a quiet load: the rows shown stay, dimmed
const problem = ref('')
const lang = computed(() => locale.value as Lang)
const editingId = ref('') // the entry in the edit drawer
const viewing = ref({ id: '', start: 0 }) // the entry whose receipts are open, and which one
const highlighted = ref('') // the entry just changed, marked as a new one is
const editing = computed(() => list.value?.entries.find((entry) => entry.entry_id === editingId.value))
const viewed = computed(() => list.value?.entries.find((entry) => entry.entry_id === viewing.value.id))

const shown = computed(() => {
  const entries = list.value?.entries ?? []
  const matching = entries.filter(
    (entry) => passes(entry, appliedFilters.value, currency.value) && matchesSearch(entry, search.value),
  )
  return inOrder(matching, appliedFilters.value.order, currency.value)
})
const filterOptions = computed(() => ({
  categories: categoryOptions(list.value?.entries ?? [], filters.value.categories),
  receipts: [
    { value: 'with' as const, label: t('entries.withReceipt') },
    { value: 'without' as const, label: t('entries.withoutReceipt') },
  ],
  currency: currency.value,
}))
const isFiltered = computed(() => isFiltering(appliedFilters.value) || isSearching(search.value))
const isLooking = computed(() => isSearchWaiting.value || isFilterWaiting.value) // about to change
// A typed search shows the magnifier while it waits; the headers' choices show dots.
function waitingFor(): Waiting | null {
  if (isSearchWaiting.value) return 'searching'
  return isFilterWaiting.value ? 'filtering' : null
}
// The rows while a search waits (they pulse, motion.css) or a new span loads (dimmed).
const searchBadge = useSearchBadge(
  () => [search.value, appliedFilters.value],
  () => isFiltered.value || appliedFilters.value.order !== 'newest',
  waitingFor,
  () => shown.value.length,
)
// The rows blur while the search badge shows (motion.css) and dim while a new span loads.
const rowsState = computed(() => {
  if (searchBadge.value) return 'searching'
  return isRefreshing.value ? 'refreshing' : ''
})
const currencies = computed(() => currenciesIn(list.value?.totals_minor_units ?? {}))
const currency = computed(() => shownCurrency(currencies.value))
// The server's totals cover every entry, even past the 200 shown; the search and column
// filters are ours.
function totalOf(kind: Entry['direction']): number {
  if (!isFiltered.value) return list.value?.totals_minor_units[kind]?.[currency.value] ?? 0
  const matching = shown.value.filter((entry) => entry.direction === kind && entry.currency === currency.value)
  return matching.reduce((sum, entry) => sum + entry.amount_minor, 0)
}
const counts = computed((): EntryCounts | null =>
  list.value && !isLoading.value && !problem.value
    ? { shown: shown.value.length, spending: totalOf('spending'), income: totalOf('income') }
    : null,
)
// The span in words: "Desember" for a whole month, else "1 Okt – 8 Des 2026".
const isWholeMonth = computed(() => sameRange(range.value, periodBounds(periodKey(range.value.from, 'month'), 'month')))
const spanWords = computed(() =>
  isWholeMonth.value
    ? monthName(lang.value, periodKey(range.value.from, 'month'))
    : rangeLabel(lang.value, range.value.from, range.value.to),
)
const emptyTitle = computed(() =>
  isWholeMonth.value ? t('entries.emptyTitle', { month: spanWords.value }) : t('entries.emptyRange'),
)

// quietly: after a change or a new filter, the rows stay in place, dimmed, instead of
// turning to scribbles; the new ones then fade in and the rest slide into place.
async function load(quietly = false): Promise<void> {
  isLoading.value = !quietly
  isRefreshing.value = quietly
  try {
    const span = { date_from: range.value.from, date_to: range.value.to }
    list.value = await loadRange(session.businessId, span, direction.value)
    problem.value = ''
  } catch (error) {
    problem.value = failureMessage(error)
  } finally {
    isLoading.value = false
    isRefreshing.value = false
  }
}

function clearFilters(): void {
  filters.value = NO_FILTERS
  search.value = ''
}

async function changed(entry?: Entry): Promise<void> {
  if (entry) highlighted.value = entry.entry_id
  await load(true)
}

// Saving in the drawer closes it; a receipt added or replaced there keeps it open.
async function changedInDrawer(entry?: Entry): Promise<void> {
  if (entry) editingId.value = ''
  await changed(entry)
}

async function deleted(): Promise<void> {
  editingId.value = ''
  await load(true)
}

function viewFromDrawer(start: number): void {
  viewing.value = { id: editingId.value, start }
  editingId.value = ''
}

function editFromViewer(): void {
  editingId.value = viewing.value.id
  viewing.value = { id: '', start: 0 }
}

// The oldest entry's day, for "every month"; the list works without it.
async function loadFirstDay(): Promise<void> {
  try {
    firstDay.value = (await loadTotals(session.businessId, { from: today.value, to: today.value }, 'day')).first_day
  } catch {
    firstDay.value = null
  }
}

onMounted(() => Promise.all([load(), loadFirstDay()]))
watch(
  () => session.businessId,
  () => Promise.all([load(), loadFirstDay()]),
)
watch([range, direction], () => load(true))
</script>

<template>
  <div class="flex flex-col gap-3.5 md:gap-[22px]">
    <EntryFilters
      v-model:range="range"
      v-model:direction="direction"
      v-model:search="search"
      v-model:search-waiting="isSearchWaiting"
      :today="today"
      :first-day="firstDay"
      :currencies="currencies"
      :currency="currency"
      :counts="counts"
      :is-loading="isLoading"
    />
    <span v-if="isLoading" class="sr-only" role="status">{{ $t('entries.loading', { month: spanWords }) }}</span>
    <span v-else-if="isLooking" class="sr-only" role="status">{{ $t('entries.searching') }}</span>
    <!-- The searching badge sits over whichever shows: the rows, or "no entries match". -->
    <div class="relative flex flex-col gap-3.5 md:gap-[22px]">
      <SearchingBadge v-if="searchBadge" :state="searchBadge" />
      <ErrorState v-if="problem" :title="problem" :note="$t('common.nothingLost')" ghost="table" @retry="load()" />
      <EmptyState v-else-if="!isLoading && isFiltered && !shown.length" :title="$t('entries.noMatch')">
        {{ $t('entries.noMatchNote') }}
        <template #action>
          <button type="button" class="btn btn-plum md:h-12" @click="clearFilters">
            {{ $t('entries.clearFilters') }}
          </button>
        </template>
      </EmptyState>
      <EmptyState v-else-if="!isLoading && list && !shown.length" :title="emptyTitle">
        {{ $t('entries.emptyNote') }}
        <i class="text-ink">{{ $t('common.quoted', { text: $t('common.exampleEntry') }) }}</i
        >.
        <template v-if="isPathOpen('/add', session.me?.is_frozen === true)" #action>
          <RouterLink to="/add" class="dc-breathe btn btn-plum no-underline md:h-12">
            <Plus class="size-[18px]" aria-hidden="true" />{{ $t('home.addEntry') }}
          </RouterLink>
        </template>
      </EmptyState>
      <template v-else>
        <p class="m-0 -mt-1 flex items-center justify-end gap-1 text-xs font-semibold text-muted md:hidden">
          {{ $t('entries.swipeHint') }} <ChevronsRight class="size-3.5" aria-hidden="true" />
        </p>
        <EntryTable
          v-model:filters="filters"
          v-model:range="range"
          :filter-options="filterOptions"
          class="max-md:hidden"
          :class="rowsState"
          :label="$t('entries.tableLabel', { month: spanWords })"
          :entries="shown"
          :business-id="session.businessId"
          :loading="isLoading"
          :highlighted="highlighted"
          @edit="editingId = $event.entry_id"
          @view="viewing = { id: $event.entry_id, start: 0 }"
          @changed="changed"
        />
        <EntryCards
          v-model:filters="filters"
          v-model:range="range"
          :filter-options="filterOptions"
          class="md:hidden"
          :class="rowsState"
          :label="$t('entries.tableLabel', { month: spanWords })"
          :entries="shown"
          :business-id="session.businessId"
          :loading="isLoading"
          :highlighted="highlighted"
          @edit="editingId = $event.entry_id"
          @view="viewing = { id: $event.entry_id, start: 0 }"
          @changed="changed"
        />
        <p v-if="list && !isLoading" class="m-0 text-sm text-muted">
          {{ $t('entries.showing', { n: shown.length })
          }}<template v-if="list.is_truncated"> · {{ $t('entries.capped') }}</template>
        </p>
      </template>
    </div>
    <EntryDrawer
      v-if="editing"
      :key="editing.entry_id"
      :entry="editing"
      :business-id="session.businessId"
      @close="editingId = ''"
      @changed="changedInDrawer"
      @deleted="deleted"
      @view="viewFromDrawer"
    />
    <ReceiptViewer
      v-if="viewed?.receipts?.length"
      :entry="viewed"
      :business-id="session.businessId"
      :start="viewing.start"
      @close="viewing = { id: '', start: 0 }"
      @changed="load(true)"
      @edit="editFromViewer"
    />
  </div>
</template>
