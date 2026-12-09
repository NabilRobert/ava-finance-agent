<script setup lang="ts">
// One entry in a list (component sheet: EntryRow): its category's round icon, the name with
// its category and when, and the amount, spending in the spending colour, income with a +
// in the income colour.
import { useI18n } from 'vue-i18n'
import { formatMoney } from '@/lib/money'
import { entryWhen } from '@/lib/month'
import type { Entry } from '@/lib/types'
import CategoryIcon from './CategoryIcon.vue'

defineProps<{ entry: Entry }>()
const { locale } = useI18n()
</script>

<template>
  <li class="flex items-center gap-3 border-b border-line py-2.5 last:border-b-0">
    <CategoryIcon :category="entry.category ?? (entry.direction === 'income' ? 'Gaji' : null)" />
    <span class="flex min-w-0 flex-1 flex-col">
      <span class="truncate text-[15px] font-semibold">{{ entry.transaction_name }}</span>
      <span class="truncate text-[13px] text-muted"
        >{{ entry.category ?? 'Lainnya' }} · {{ entryWhen(entry, locale)
        }}<template v-if="entry.edited_at"> · {{ $t('edit.edited') }}</template></span
      >
    </span>
    <span
      class="flex items-center gap-1 text-[15px] font-bold whitespace-nowrap"
      :class="entry.direction === 'income' ? 'text-pos' : 'text-neg'"
    >
      {{ entry.direction === 'income' ? '+' : '' }}{{ formatMoney(entry.amount_minor, entry.currency) }}
      <slot />
    </span>
  </li>
</template>
