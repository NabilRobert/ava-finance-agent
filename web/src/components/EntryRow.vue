<script setup lang="ts">
// One entry: an arrow for spending or income, its name, category and day, and the amount.
import { ArrowDownLeft, ArrowUpRight } from 'lucide-vue-next'
import { formatMoney } from '@/lib/money'
import type { Entry } from '@/lib/types'

defineProps<{ entry: Entry }>()
</script>

<template>
  <li class="flex items-center gap-3 py-3">
    <span
      class="grid size-10 shrink-0 place-items-center rounded-2xl"
      :class="entry.direction === 'income' ? 'bg-mint text-brand' : 'bg-blush text-plum'"
    >
      <ArrowDownLeft v-if="entry.direction === 'income'" class="size-5" aria-label="Income" />
      <ArrowUpRight v-else class="size-5" aria-label="Spending" />
    </span>
    <span class="min-w-0 flex-1">
      <span class="block truncate font-medium">{{ entry.transaction_name }}</span>
      <span class="block text-sm text-muted">{{ entry.category ?? 'Other' }} · {{ entry.occurred_on }}</span>
    </span>
    <span class="font-semibold tabular-nums" :class="entry.direction === 'income' ? 'text-teal' : ''">
      {{ entry.direction === 'income' ? '+' : '' }}{{ formatMoney(entry.amount_minor, entry.currency) }}
    </span>
    <slot />
  </li>
</template>
