<script setup lang="ts">
// The desktop ledger: marker, date, name, category, amount and receipt in columns, with
// grey placeholder rows while a month opens.
import { ArrowDownLeft, ArrowUpRight } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { shortDate } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import type { Entry } from '@/lib/types'
import AttachButton from '@/components/AttachButton.vue'
import ScribbleLines from '@/components/ScribbleLines.vue'
import CategoryChip from './CategoryChip.vue'

const PLACEHOLDER_ROWS = 6
const COLUMNS = 'grid grid-cols-[56px_90px_minmax(0,1.6fr)_minmax(0,1fr)_180px_120px] items-center px-5'

defineProps<{ entries: Entry[]; businessId: string | null; loading?: boolean }>()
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
      <span class="text-base text-muted" role="cell">{{ shortDate(entry.occurred_on, locale as Lang) }}</span>
      <span class="truncate pr-3" role="cell">{{ entry.transaction_name }}</span>
      <span class="flex min-w-0" role="cell">
        <CategoryChip :entry="entry" />
      </span>
      <span class="text-right" :class="entry.direction === 'income' ? 'text-pos' : ''" role="cell">
        {{ entry.direction === 'income' ? '+' : '' }}{{ formatMoney(entry.amount_minor, entry.currency) }}
      </span>
      <span class="flex justify-end" role="cell"
        ><AttachButton :entry="entry" :business-id="businessId" compact
      /></span>
    </div>
  </div>
</template>
