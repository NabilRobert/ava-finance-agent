<script setup lang="ts">
// An entry's category as the ledger shows it: its colour square and name. Spending Ava
// couldn't place reads "Pilih kategori" in plum with a dashed edge; income without one
// reads "Pemasukan". (Moving a saved entry needs a route the server doesn't have yet.)
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { colorOf } from '@/lib/categories'
import type { Entry } from '@/lib/types'

const props = defineProps<{ entry: Entry; small?: boolean }>()
const { t } = useI18n()
const isUnplaced = computed(() => props.entry.direction === 'spending' && !props.entry.category)
const label = computed(() => {
  if (props.entry.category) return props.entry.category
  return props.entry.direction === 'income' ? t('common.income') : t('entries.pickCategory')
})
</script>

<template>
  <span
    class="inline-flex max-w-full items-center gap-2 rounded-xs"
    :class="[
      small ? 'gap-1.5 text-[13px]' : 'h-[34px] text-base md:-ml-[11px] md:border md:border-dashed md:px-2.5',
      isUnplaced ? 'text-plum-ink md:border-plum' : 'text-ink md:border-transparent',
      small && !isUnplaced ? 'text-muted' : '',
    ]"
  >
    <span
      class="shrink-0 rounded-xs"
      :class="small ? 'size-[7px]' : 'size-2'"
      :style="{ background: isUnplaced ? 'var(--color-plum)' : colorOf(entry.category) }"
    />
    <span class="truncate">{{ label }}</span>
  </span>
</template>
