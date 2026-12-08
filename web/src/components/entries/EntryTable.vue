<script setup lang="ts">
// The desktop ledger: marker, date, name, category, amount and receipt in columns, with
// grey placeholder rows while a month opens. The name opens the edit drawer, the category
// its menu, and the receipt column the viewer (D32).
import { ArrowDownLeft, ArrowUpRight } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { entryWhen } from '@/lib/month'
import type { Entry } from '@/lib/types'
import ScribbleLines from '@/components/ScribbleLines.vue'
import CategoryCell from './CategoryCell.vue'
import ReceiptCell from './ReceiptCell.vue'

const PLACEHOLDER_ROWS = 6
// The date column fits "12 Des 2026, 19:30" and Japanese's "2026年12月12日, 19:30"; the gap
// keeps it clear of the name; the category keeps room for "Kesehatan".
const COLUMNS = 'grid grid-cols-[56px_176px_minmax(0,1.5fr)_minmax(132px,1fr)_150px_110px] items-center gap-x-4 px-5'

defineProps<{ entries: Entry[]; businessId: string | null; loading?: boolean; highlighted?: string }>()
const emit = defineEmits<{ edit: [entry: Entry]; view: [entry: Entry]; changed: [entry?: Entry] }>()
const { locale } = useI18n()
</script>

<template>
  <div class="rounded-xs border border-line bg-card" role="table">
    <div :class="COLUMNS" class="h-11 bg-sunk text-[13px] tracking-[0.07em] text-muted uppercase" role="row">
      <span />
      <span role="columnheader">{{ $t('common.date') }}</span>
      <span role="columnheader">{{ $t('common.name') }}</span>
      <span role="columnheader">{{ $t('common.category') }}</span>
      <span class="text-right" role="columnheader">{{ $t('common.amount') }}</span>
      <span class="text-right" role="columnheader">{{ $t('common.receipt') }}</span>
    </div>
    <template v-if="loading">
      <div
        v-for="row in PLACEHOLDER_ROWS"
        :key="row"
        :class="COLUMNS"
        class="h-[50px] gap-4 border-t border-line"
        aria-hidden="true"
      >
        <span class="size-[26px] rounded-full border border-dashed border-muted/60" />
        <ScribbleLines :widths="[0.25]" />
        <ScribbleLines :widths="[0.5 + (row % 3) * 0.15]" />
        <ScribbleLines :widths="[0.35]" />
        <span class="ml-auto w-24"><ScribbleLines :widths="[0.9]" /></span>
        <span />
      </div>
    </template>
    <div
      v-for="entry in entries"
      v-else
      :key="entry.entry_id"
      :class="COLUMNS"
      class="h-[47px] border-t border-line text-[17px]"
      role="row"
    >
      <span
        class="grid size-[26px] place-items-center rounded-full text-[#0d2b38]"
        :class="entry.direction === 'income' ? 'bg-mint' : 'bg-blush'"
      >
        <ArrowDownLeft v-if="entry.direction === 'income'" class="size-3.5" :aria-label="$t('common.income')" />
        <ArrowUpRight v-else class="size-3.5" :aria-label="$t('common.spending')" />
      </span>
      <span class="text-base text-muted" role="cell"
        >{{ entryWhen(entry, locale, 'withYear')
        }}<template v-if="entry.edited_at"> · {{ $t('edit.edited') }}</template></span
      >
      <span class="min-w-0 pr-3" role="cell">
        <button
          type="button"
          class="max-w-full truncate text-left hover:text-brand-ink"
          :aria-label="$t('edit.open', { name: entry.transaction_name })"
          data-test="edit-entry"
          @click="emit('edit', entry)"
        >
          <span :class="entry.entry_id === highlighted ? 'highlighter' : ''">{{ entry.transaction_name }}</span>
        </button>
      </span>
      <span class="flex min-w-0" role="cell">
        <CategoryCell :entry="entry" :business-id="businessId" @changed="emit('changed', $event)" />
      </span>
      <span class="text-right" :class="entry.direction === 'income' ? 'text-pos' : ''" role="cell">
        {{ entry.direction === 'income' ? '+' : '' }}{{ formatMoney(entry.amount_minor, entry.currency) }}
      </span>
      <span class="flex justify-end" role="cell">
        <ReceiptCell :entry="entry" :business-id="businessId" @view="emit('view', entry)" @attached="emit('changed')" />
      </span>
    </div>
  </div>
</template>
