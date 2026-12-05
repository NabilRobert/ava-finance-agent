<script setup lang="ts">
// The phone's bottom bar: four pages, and in the middle a round plum + to add an entry.
import type { Page } from '@/lib/pages'

defineProps<{ pages: Page[] }>()
</script>

<template>
  <nav
    class="fixed inset-x-0 bottom-0 z-10 grid grid-cols-5 items-center border-t border-line bg-card px-2 pt-1.5 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:hidden"
    aria-label="Pages"
  >
    <template v-for="item in pages" :key="item.name">
      <div v-if="item.name === 'add'" class="flex justify-center">
        <RouterLink
          :to="item.path"
          :aria-label="$t(item.label)"
          class="-mt-[22px] grid size-14 place-items-center rounded-full bg-plum text-white shadow-[0_6px_16px_rgb(119_110_154/0.45)] transition-transform duration-[90ms] active:scale-95"
        >
          <component :is="item.icon" class="size-7" aria-hidden="true" />
        </RouterLink>
      </div>
      <RouterLink
        v-else
        :to="item.path"
        :aria-label="$t(item.label)"
        class="flex h-[52px] flex-col items-center justify-center gap-[3px] text-xs text-muted no-underline"
        :exact-active-class="'!text-brand-ink font-semibold'"
      >
        <component :is="item.icon" class="size-5" aria-hidden="true" />
        <span>{{ $t(item.label) }}</span>
      </RouterLink>
    </template>
  </nav>
</template>
