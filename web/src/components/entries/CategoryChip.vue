<script setup lang="ts">
// An entry's category (component sheet: CategoryChip): a tinted pill with its colour square,
// in the category's own colours (lib/categories.ts: lookOf). small is the quiet version
// under a name in a list. Spending Yosan couldn't place reads "Pilih kategori" with a dashed
// edge in the link colour; income without one reads "Pemasukan". CategoryCell makes it a
// button that moves the entry (D32).
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { lookOf } from '@/lib/categories'
import type { Entry } from '@/lib/types'

// cell: the ledger's version, a fixed-width chip with the category's icon (desktop 146px,
// phone 118px), so the column lines up.
const props = defineProps<{ entry: Entry; small?: boolean; cell?: 'desktop' | 'phone' }>()
const { t } = useI18n()
const isUnplaced = computed(() => props.entry.direction === 'spending' && !props.entry.category)
const look = computed(() => lookOf(props.entry.category ?? (props.entry.direction === 'income' ? 'Gaji' : null)))
const label = computed(() => {
  if (props.entry.category) return props.entry.category
  return props.entry.direction === 'income' ? t('common.income') : t('entries.pickCategory')
})
</script>

<template>
  <span
    v-if="small"
    class="inline-flex max-w-full items-center gap-1.5 text-[13px] text-muted"
    :class="isUnplaced ? 'text-plum-ink' : ''"
  >
    <span
      class="size-[7px] shrink-0 rounded-[2px]"
      :style="{ background: isUnplaced ? 'var(--color-plum)' : look.swatch }"
    />
    <span class="truncate">{{ label }}</span>
  </span>
  <span
    v-else-if="cell"
    class="inline-flex items-center justify-start font-bold whitespace-nowrap"
    :class="[
      cell === 'desktop'
        ? 'w-[146px] gap-1.5 rounded-xl py-1 pr-2.5 pl-2 text-[13px]'
        : 'w-[118px] gap-[5px] rounded-[11px] py-[3px] pr-[9px] pl-[7px] text-xs',
      isUnplaced ? 'border border-dashed border-plum-ink text-plum-ink' : '',
    ]"
    :style="isUnplaced ? undefined : { background: look.tint, color: look.ink }"
  >
    <component :is="look.icon" class="size-3.5 shrink-0" aria-hidden="true" />
    <span class="truncate">{{ label }}</span>
  </span>
  <span
    v-else
    class="chip max-w-full"
    :class="isUnplaced ? 'border border-dashed border-plum-ink text-plum-ink' : ''"
    :style="isUnplaced ? undefined : { background: look.tint, color: look.ink }"
  >
    <span
      class="size-2 shrink-0 rounded-[3px]"
      :style="{ background: isUnplaced ? 'var(--color-plum)' : look.swatch }"
    />
    <span class="truncate">{{ label }}</span>
  </span>
</template>
