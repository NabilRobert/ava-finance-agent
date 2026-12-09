<script setup lang="ts">
// "Perlu dicek · 2 catatan tanpa kategori · Lihat" (component sheet: UncategorisedNote): a
// dashed card linking to Entries to sort them. Home shows it on a business's view, Wawasan
// for everyone; nothing shows when every entry has one.
import { Tag } from 'lucide-vue-next'

defineProps<{ count: number }>()
</script>

<template>
  <RouterLink
    v-if="count"
    to="/entries"
    class="flex items-center gap-3 rounded-[18px] border border-dashed border-plum-ink bg-card px-4 py-3.5 text-ink no-underline"
    data-test="uncategorised"
  >
    <span class="grid size-9 shrink-0 place-items-center rounded-full bg-(--cat-red-tint) text-neg">
      <Tag class="size-[18px]" aria-hidden="true" />
    </span>
    <span class="flex min-w-0 flex-1 flex-col">
      <span class="kicker">{{ $t('home.business.check') }}</span>
      <span class="text-[15px] font-semibold">{{ $t('home.business.uncategorised', { n: count }) }}</span>
    </span>
    <span class="text-sm font-bold text-plum-ink">{{ $t('home.business.look') }}</span>
  </RouterLink>
</template>
