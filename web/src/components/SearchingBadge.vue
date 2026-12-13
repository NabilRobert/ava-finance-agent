<script setup lang="ts">
// Catatan's search over the rows it changes, which blur meanwhile (motion.css: .searching):
// a bold magnifier alone, circling as it scans while a typed search waits (.search-orbit), or
// three pulsing dots while the column filters do, then for a moment a check that draws itself when entries matched, or an X when none did
// (lib/searchBadge.ts decides which). Decorative: the page's status line tells screen readers.
//
// It sits in the middle of the part of the results that's on screen, not of the whole
// list, which may run far below the fold; it follows as the page scrolls.
import { Check, Search, X } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import type { SearchBadgeState } from '@/lib/searchBadge'

const DOT_DELAYS = ['0s', '0.2s', '0.4s'] // one after another, as Ask's typing dots

defineProps<{ state: SearchBadgeState }>()
const root = ref<HTMLElement | null>(null)
const middle = ref<number | null>(null) // px from the top of the results; null until measured

function placeInView(): void {
  const results = root.value?.parentElement?.getBoundingClientRect()
  if (!results) return
  const shownTop = Math.max(results.top, 0)
  const shownBottom = Math.min(results.bottom, window.innerHeight)
  middle.value = (shownTop + shownBottom) / 2 - results.top
}

onMounted(() => {
  placeInView()
  window.addEventListener('scroll', placeInView, { passive: true })
  window.addEventListener('resize', placeInView)
})
onBeforeUnmount(() => {
  window.removeEventListener('scroll', placeInView)
  window.removeEventListener('resize', placeInView)
})
</script>

<template>
  <div
    ref="root"
    class="search-mark pointer-events-none absolute inset-x-0 z-10 flex -translate-y-1/2 justify-center text-ink"
    :style="{ top: middle === null ? '50%' : `${middle}px` }"
    aria-hidden="true"
    :data-test="`search-badge-${state}`"
  >
    <Search v-if="state === 'searching'" class="search-orbit size-14" :stroke-width="3" />
    <span v-else-if="state === 'filtering'" class="flex gap-2.5">
      <span
        v-for="delay in DOT_DELAYS"
        :key="delay"
        class="size-3.5 rounded-full bg-current motion-safe:animate-[pulse-dot_1s_infinite]"
        :style="{ animationDelay: delay }"
      />
    </span>
    <Check v-else-if="state === 'found'" class="search-found size-16 text-pos" :stroke-width="3" />
    <X v-else class="size-16 text-neg animate-drop" :stroke-width="3" />
  </div>
</template>
