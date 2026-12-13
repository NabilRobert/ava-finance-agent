<script setup lang="ts">
// Catatan's search over the rows it changes, which blur meanwhile (motion.css: .searching):
// a bold magnifier alone, circling as it scans while the search waits (.search-orbit), then
// for a moment a check that draws itself when entries matched, or an X when none did
// (lib/searchBadge.ts decides which). Decorative: the page's status line tells screen readers.
import { Check, Search, X } from 'lucide-vue-next'
import type { SearchBadgeState } from '@/lib/searchBadge'

defineProps<{ state: SearchBadgeState }>()
</script>

<template>
  <div
    class="search-mark pointer-events-none absolute inset-x-0 top-16 z-10 flex justify-center text-ink"
    aria-hidden="true"
    :data-test="`search-badge-${state}`"
  >
    <Search v-if="state === 'searching'" class="search-orbit size-14" :stroke-width="3" />
    <Check v-else-if="state === 'found'" class="search-found size-16 text-pos" :stroke-width="3" />
    <X v-else class="size-16 text-neg animate-drop" :stroke-width="3" />
  </div>
</template>
