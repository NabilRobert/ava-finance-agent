<script setup lang="ts">
// The phone's bottom bar: four pages and, in the middle, a round + to add an entry.
import type { Page } from '@/lib/pages'

defineProps<{ pages: Page[] }>()
</script>

<template>
  <nav
    class="fixed inset-x-0 bottom-0 z-10 flex items-end justify-around border-t border-line bg-card px-2 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] md:hidden"
    aria-label="Pages"
  >
    <RouterLink
      v-for="page in pages"
      :key="page.name"
      :to="page.path"
      :aria-label="page.label"
      :class="
        page.name === 'add'
          ? '-mt-7 grid size-14 place-items-center rounded-full bg-plum text-white shadow-lg'
          : 'flex flex-col items-center gap-0.5 px-2 text-xs text-muted'
      "
      :exact-active-class="page.name === 'add' ? '' : '!text-brand dark:!text-mint'"
    >
      <component :is="page.icon" :class="page.name === 'add' ? 'size-7' : 'size-5'" aria-hidden="true" />
      <span v-if="page.name !== 'add'">{{ page.label }}</span>
    </RouterLink>
  </nav>
</template>
