<script setup lang="ts">
// The phone ledger: a table card with date, the name over its category, the amount and a
// receipt button, in 52px rows; sketched in scribbles while a month opens. The name opens
// the edit drawer, the category its sheet, the receipt the viewer (D32).
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { entryWhen } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import type { Entry } from '@/lib/types'
import ScribbleLines from '@/components/ScribbleLines.vue'
import CategoryCell from './CategoryCell.vue'
import ReceiptCell from './ReceiptCell.vue'

const PLACEHOLDER_ROWS = 6
const COLUMNS = 'grid grid-cols-[52px_minmax(0,1fr)_auto_44px] items-center gap-2 pr-1 pl-3'

defineProps<{ entries: Entry[]; businessId: string | null; loading?: boolean; highlighted?: string }>()
const emit = defineEmits<{ edit: [entry: Entry]; view: [entry: Entry]; changed: [entry?: Entry] }>()
const { locale } = useI18n()
</script>

<template>
  <div class="overflow-hidden rounded-xs border border-line bg-card">
    <div :class="COLUMNS" class="h-[34px] bg-sunk text-xs tracking-[0.07em] text-muted uppercase" aria-hidden="true">
      <span>{{ $t('entries.dateShort') }}</span>
      <span>{{ $t('entries.entry') }}</span>
      <span class="text-right">{{ $t('common.amount') }}</span>
      <span />
    </div>
    <template v-if="loading">
      <div
        v-for="row in PLACEHOLDER_ROWS"
        :key="row"
        :class="COLUMNS"
        class="min-h-[52px] border-t border-line"
        aria-hidden="true"
      >
        <ScribbleLines :widths="[0.6]" />
        <ScribbleLines :widths="[0.5 + (row % 3) * 0.15]" />
        <span class="w-14"><ScribbleLines :widths="[0.9]" /></span>
        <span />
      </div>
    </template>
    <div
      v-for="entry in entries"
      v-else
      :key="entry.entry_id"
      :class="COLUMNS"
      class="min-h-[52px] border-t border-line"
    >
      <span class="text-sm text-muted"
        >{{ entryWhen(entry, locale as Lang)
        }}<template v-if="entry.edited_at"> · {{ $t('edit.edited') }}</template></span
      >
      <span class="flex min-w-0 flex-col">
        <button
          type="button"
          class="truncate text-left text-base"
          :aria-label="$t('edit.open', { name: entry.transaction_name })"
          @click="emit('edit', entry)"
        >
          <span :class="entry.entry_id === highlighted ? 'highlighter' : ''">{{ entry.transaction_name }}</span>
        </button>
        <CategoryCell :entry="entry" :business-id="businessId" small @changed="emit('changed', $event)" />
      </span>
      <span class="text-right text-[15px]" :class="entry.direction === 'income' ? 'text-pos' : ''">
        {{ entry.direction === 'income' ? '+' : '' }}{{ formatMoney(entry.amount_minor, entry.currency) }}
      </span>
      <ReceiptCell
        class="justify-self-center"
        :entry="entry"
        :business-id="businessId"
        @view="emit('view', entry)"
        @attached="emit('changed')"
      />
    </div>
  </div>
</template>
