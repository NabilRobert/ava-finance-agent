<script setup lang="ts">
// The desktop sidebar: every page this person may open, the current one highlighted.
import type { Page } from '@/lib/pages'

defineProps<{ pages: Page[] }>()
</script>

<template>
  <nav class="hidden w-60 shrink-0 flex-col gap-1 border-r border-line bg-card p-4 md:flex" aria-label="Pages">
    <p class="mb-6 px-3 text-2xl font-semibold tracking-tight text-brand dark:text-mint">Ava</p>
    <RouterLink
      v-for="page in pages"
      :key="page.name"
      :to="page.path"
      class="flex items-center gap-3 rounded-xl px-3 py-2 text-muted hover:bg-page"
      active-class="!bg-brand !text-white"
      exact-active-class="!bg-brand !text-white"
    >
      <component :is="page.icon" class="size-5" aria-hidden="true" />
      {{ page.label }}
    </RouterLink>
  </nav>
</template>
