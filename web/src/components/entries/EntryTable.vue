<script setup lang="ts">
// The desktop ledger (component sheet: EntryTable; board DesktopEntries): the category's round
// icon, date, name, amount, category and receipt, in a rounded card, with placeholder rows
// while a span opens. The name opens the edit drawer, the category its menu, and the receipt
// column the viewer (D32). An edited entry carries a pencil before its name.
import { computed } from 'vue'
import { Pencil } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { entryTime, numericDate } from '@/lib/month'
import type { ColumnFilters, ColumnOptions } from '@/lib/columnFilters'
import type { DayRange } from '@/lib/dateRange'
import type { Entry } from '@/lib/types'
import CategoryIcon from '@/components/CategoryIcon.vue'
import ScribbleLines from '@/components/ScribbleLines.vue'
import CategoryCell from './CategoryCell.vue'
import FilterableHeader from './FilterableHeader.vue'
import ReceiptCell from './ReceiptCell.vue'
import type { Lang } from '@/lib/preferences'

const PLACEHOLDER_ROWS = 6
// The board's columns: icon 44, date 140 ("07/12/26 · 19:30"; 168 in Japanese, board
// DesktopEntriesJa), name, amount 140, category, receipt 56. Amounts line up because
// spending keeps the room a "+" takes. Whole class names, so Tailwind finds them.
const COLUMNS_BY_LANG: Record<Lang, string> = {
  id: 'grid-cols-[44px_140px_minmax(0,1.5fr)_140px_minmax(0,1fr)_56px]',
  en: 'grid-cols-[44px_140px_minmax(0,1.5fr)_140px_minmax(0,1fr)_56px]',
  ja: 'grid-cols-[44px_168px_minmax(0,1.5fr)_140px_minmax(0,1fr)_56px]',
}

defineProps<{
  entries: Entry[]
  businessId: string | null
  loading?: boolean
  highlighted?: string
  filterOptions?: ColumnOptions
  label?: string
}>()
// The page's column filters (Catatan); without them the headers are plain text.
const filters = defineModel<ColumnFilters>('filters')
const range = defineModel<DayRange>('range') // the page's span, for the Date header
const emit = defineEmits<{ edit: [entry: Entry]; view: [entry: Entry]; changed: [entry?: Entry] }>()
const { locale } = useI18n()
const columns = computed(() => `grid ${COLUMNS_BY_LANG[locale.value as Lang]} items-center gap-x-4 px-6`)

function when(entry: Entry): string {
  const time = entryTime(entry, locale.value as never)
  return time ? `${numericDate(entry.occurred_on)} · ${time}` : numericDate(entry.occurred_on)
}
</script>

<template>
  <div class="card overflow-hidden text-[15px]" role="table" :aria-label="label">
    <div :class="columns" class="kicker h-11 bg-sunk" role="row">
      <span />
      <span role="columnheader">
        <FilterableHeader v-model:filters="filters" v-model:range="range" column="date" />
      </span>
      <span role="columnheader">{{ $t('common.name') }}</span>
      <span class="pl-[11px]" role="columnheader">
        <FilterableHeader v-model:filters="filters" column="amount" :options="filterOptions" />
      </span>
      <span class="pl-4" role="columnheader">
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
        class="h-[52px] border-t border-line"
        aria-hidden="true"
      >
        <span class="size-8 rounded-full bg-line" />
        <ScribbleLines :widths="[0.6]" />
        <ScribbleLines :widths="[0.5 + (row % 3) * 0.15]" />
        <ScribbleLines :widths="[0.7]" />
        <ScribbleLines :widths="[0.5]" />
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
        class="h-[52px] border-t border-line"
        role="row"
      >
        <CategoryIcon :category="entry.category ?? (entry.direction === 'income' ? 'Gaji' : null)" size="sm" />
        <span class="text-muted" role="cell">{{ when(entry) }}</span>
        <span class="flex min-w-0 items-center gap-1.5 pr-3" role="cell">
          <Pencil v-if="entry.edited_at" class="size-3.5 shrink-0 text-muted" :aria-label="$t('edit.edited')" />
          <button
            type="button"
            class="max-w-full truncate text-left font-semibold hover:text-brand-ink"
            :aria-label="$t('edit.open', { name: entry.transaction_name })"
            data-test="edit-entry"
            @click="emit('edit', entry)"
          >
            <span :class="entry.entry_id === highlighted ? 'highlighter' : ''">{{ entry.transaction_name }}</span>
          </button>
        </span>
        <span
          class="font-bold whitespace-nowrap tabular-nums"
          :class="entry.direction === 'income' ? 'text-pos' : 'text-neg'"
          role="cell"
        >
          <span v-if="entry.direction === 'income'">+</span><span v-else class="inline-block w-[11px]" />{{
            formatMoney(entry.amount_minor, entry.currency)
          }}
        </span>
        <span class="flex min-w-0 pl-4" role="cell">
          <CategoryCell :entry="entry" :business-id="businessId" cell="desktop" @changed="emit('changed', $event)" />
        </span>
        <span class="flex justify-end" role="cell">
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
</template>
