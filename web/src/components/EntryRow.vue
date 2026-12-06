<script setup lang="ts">
// One entry in a list: a mint (income) or blush (spending) marker, the name with its
// category and day, and the amount; income in the positive colour with a +.
import { ArrowDownLeft, ArrowUpRight } from 'lucide-vue-next'
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { entryWhen } from '@/lib/month'
import type { Lang } from '@/lib/preferences'
import type { Entry } from '@/lib/types'

defineProps<{ entry: Entry }>()
const { locale } = useI18n()
</script>

<template>
  <li class="grid grid-cols-[28px_minmax(0,1fr)_auto] items-center gap-3.5 border-b border-line py-[11px]">
    <span
      class="grid size-7 place-items-center rounded-full text-[#0d2b38]"
      :class="entry.direction === 'income' ? 'bg-mint' : 'bg-blush'"
    >
      <ArrowDownLeft v-if="entry.direction === 'income'" class="size-4" :aria-label="$t('common.income')" />
      <ArrowUpRight v-else class="size-4" :aria-label="$t('common.spending')" />
    </span>
    <span class="flex min-w-0 flex-col">
      <span class="truncate text-[17px]">{{ entry.transaction_name }}</span>
      <span class="truncate text-sm text-muted"
        >{{ entry.category ?? 'Lainnya' }} · {{ entryWhen(entry, locale as Lang)
        }}<template v-if="entry.edited_at"> · {{ $t('edit.edited') }}</template></span
      >
    </span>
    <span class="flex items-center gap-1 text-[17px]" :class="entry.direction === 'income' ? 'text-pos' : ''">
      {{ entry.direction === 'income' ? '+' : '' }}{{ formatMoney(entry.amount_minor, entry.currency) }}
      <slot />
    </span>
  </li>
</template>
