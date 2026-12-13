<script setup lang="ts">
// Catatan's search over the rows it changes: a bold magnifier on a brand-coloured disc,
// circling as it scans while the search waits (motion.css: .search-orbit), then for a moment
// a check that draws itself when entries matched, or an X when none did (lib/searchBadge.ts
// decides which). Decorative: the page's status line tells screen readers.
import { Check, Search, X } from 'lucide-vue-next'
import type { SearchBadgeState } from '@/lib/searchBadge'

defineProps<{ state: SearchBadgeState }>()
</script>

<template>
  <div class="pointer-events-none absolute inset-x-0 top-14 z-10 flex justify-center" aria-hidden="true">
    <span
      class="grid size-20 place-items-center rounded-full bg-brand text-on-brand shadow-(--shadow-pop) animate-drop"
      :data-test="`search-badge-${state}`"
    >
      <Search v-if="state === 'searching'" class="search-orbit size-9" :stroke-width="3" />
      <Check v-else-if="state === 'found'" class="search-found size-10" :stroke-width="3" />
      <X v-else class="size-10" :stroke-width="3" />
    </span>
  </div>
</template>
