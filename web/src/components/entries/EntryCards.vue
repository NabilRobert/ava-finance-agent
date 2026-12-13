<script setup lang="ts">
// The phone ledger (component sheet: EntryCards; board Entries): a five-column table in a
// rounded card that scrolls sideways (date, name, amount, category, receipt), the date
// column pinned while the rest moves. A fade on the right shows only while there is more to
// see. Placeholder rows while a month opens. The name opens the edit drawer, the category
// its picker, the receipt the viewer (D32). Ask's sources reuse it without the receipt.
import { Pencil } from 'lucide-vue-next'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { entryTime, numericDate } from '@/lib/month'
import { useSideScroll } from '@/lib/sideScroll'
import type { ColumnFilters, ColumnOptions } from '@/lib/columnFilters'
import type { DayRange } from '@/lib/dateRange'
import type { Entry } from '@/lib/types'
import ScribbleLines from '@/components/ScribbleLines.vue'
import CategoryCell from './CategoryCell.vue'
import FilterableHeader from './FilterableHeader.vue'
import ReceiptCell from './ReceiptCell.vue'
import type { Lang } from '@/lib/preferences'

const PLACEHOLDER_ROWS = 6
// The board's columns: date 76 (pinned), name 150, amount 104, category 132, receipt 52 (64
// in English, where the header reads "Receipt": board EntriesEn). Whole class names, so
// Tailwind finds them; the table's least width is their sum.
const COLUMNS_BY_LANG: Record<Lang, { grid: string; width: string }> = {
  id: { grid: 'grid-cols-[76px_150px_104px_132px_52px]', width: 'min-w-[514px]' },
  en: { grid: 'grid-cols-[76px_150px_104px_132px_64px]', width: 'min-w-[526px]' },
  ja: { grid: 'grid-cols-[76px_150px_104px_132px_52px]', width: 'min-w-[514px]' },
}
const PINNED = 'sticky left-0 z-[1] flex flex-col justify-center self-stretch pl-3.5 shadow-[1px_0_0_var(--line)]'

defineProps<{
  entries: Entry[]
  businessId: string | null
  loading?: boolean
  highlighted?: string
  filterOptions?: ColumnOptions
  label: string
}>()
// The page's column filters (Catatan); without them the headers are plain text.
const filters = defineModel<ColumnFilters>('filters')
const range = defineModel<DayRange>('range') // the page's span, for the Date header
const emit = defineEmits<{ edit: [entry: Entry]; view: [entry: Entry]; changed: [entry?: Entry] }>()
const { locale } = useI18n()
const layout = computed(() => COLUMNS_BY_LANG[locale.value as Lang])
const columns = computed(() => `grid ${layout.value.grid} items-center`)
const { hasMoreRight, measure } = useSideScroll()
</script>

<template>
  <div class="card relative overflow-hidden">
    <div
      ref="scroller"
      class="overflow-x-auto [scrollbar-width:thin]"
      role="region"
      :aria-label="label"
      tabindex="0"
      @scroll="measure"
    >
      <div :class="layout.width" role="table">
        <div :class="columns" class="kicker h-[34px] bg-sunk text-[11px]" role="row">
          <span :class="PINNED" class="bg-sunk" role="columnheader">
            <FilterableHeader
              v-model:filters="filters"
              v-model:range="range"
              column="date"
              :title="$t('entries.dateShort')"
            />
          </span>
          <span class="pl-3" role="columnheader">{{ $t('entries.entry') }}</span>
          <span class="pl-[23px]" role="columnheader">
            <FilterableHeader v-model:filters="filters" column="amount" :options="filterOptions" />
          </span>
          <span class="pl-3.5" role="columnheader">
            <FilterableHeader v-model:filters="filters" column="categories" :options="filterOptions" />
          </span>
          <span class="flex justify-end" role="columnheader">
            <FilterableHeader v-model:filters="filters" column="receipts" :options="filterOptions" />
          </span>
        </div>
        <template v-if="loading">
          <div
            v-for="row in PLACEHOLDER_ROWS"
            :key="row"
            :class="columns"
            class="min-h-[52px] border-t border-line"
            aria-hidden="true"
          >
            <span :class="PINNED" class="bg-card pr-3"><ScribbleLines :widths="[0.8]" /></span>
            <span class="pl-3"><ScribbleLines :widths="[0.5 + (row % 3) * 0.15]" /></span>
            <span class="pl-3"><ScribbleLines :widths="[0.8]" /></span>
            <span class="pl-3.5"><ScribbleLines :widths="[0.7]" /></span>
            <span />
          </div>
        </template>
        <!-- The rows close the gap a deleted one leaves (board EntryDeletedSuccess; motion.css); --row
         staggers their slide-in after a search (.search-reveal). -->
        <TransitionGroup v-else name="close-gap" tag="div" role="rowgroup">
          <div
            v-for="(entry, index) in entries"
            :key="entry.entry_id"
            :style="{ '--row': index }"
            :class="columns"
            class="min-h-[52px] border-t border-line"
            role="row"
          >
            <span :class="PINNED" class="bg-card text-[13px] leading-tight text-muted" role="cell">
              <span>{{ numericDate(entry.occurred_on) }}</span>
              <span v-if="entryTime(entry, locale as never)" class="text-xs">{{
                entryTime(entry, locale as never)
              }}</span>
            </span>
            <span class="flex min-w-0 items-center gap-1 pl-3" role="cell">
              <Pencil v-if="entry.edited_at" class="size-3 shrink-0 text-muted" :aria-label="$t('edit.edited')" />
              <button
                type="button"
                class="truncate text-left text-[15px] font-semibold text-ink"
                :aria-label="$t('edit.open', { name: entry.transaction_name })"
                @click="emit('edit', entry)"
              >
                <span :class="entry.entry_id === highlighted ? 'highlighter' : ''">{{ entry.transaction_name }}</span>
              </button>
            </span>
            <span
              class="pl-3 text-[15px] font-bold whitespace-nowrap tabular-nums"
              :class="entry.direction === 'income' ? 'text-pos' : 'text-neg'"
              role="cell"
            >
              <span v-if="entry.direction === 'income'">+</span><span v-else class="inline-block w-[11px]" />{{
                formatMoney(entry.amount_minor, entry.currency)
              }}
            </span>
            <span class="pl-3.5" role="cell">
              <CategoryCell :entry="entry" :business-id="businessId" cell="phone" @changed="emit('changed', $event)" />
            </span>
            <span class="grid justify-items-center" role="cell">
              <ReceiptCell
                :entry="entry"
                :business-id="businessId"
                @view="emit('view', entry)"
                @attached="emit('changed')"
              />
            </span>
          </div>
        </TransitionGroup>
      </div>
    </div>
    <span
      v-if="hasMoreRight"
      class="pointer-events-none absolute inset-y-0 right-0 w-8 bg-linear-to-r from-transparent to-card"
      aria-hidden="true"
    />
  </div>
</template>
