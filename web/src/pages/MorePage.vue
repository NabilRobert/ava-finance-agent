<script setup lang="ts">
// On a phone, the pages that don't fit the bottom bar.
import { computed } from 'vue'
import { ChevronRight } from 'lucide-vue-next'
import { SIDEBAR_ONLY, pagesFor } from '@/lib/pages'
import { session } from '@/lib/session'

const pages = computed(() =>
  pagesFor({ isApproved: session.me?.status === 'approved', isAdmin: Boolean(session.me?.is_admin) }, SIDEBAR_ONLY),
)
</script>

<template>
  <ul class="divide-y divide-line rounded-3xl border border-line bg-card">
    <li v-for="page in pages" :key="page.name">
      <RouterLink :to="page.path" class="flex items-center gap-3 px-5 py-4">
        <component :is="page.icon" class="size-5 text-plum dark:text-mint" aria-hidden="true" />
        <span class="flex-1">{{ page.label }}</span>
        <ChevronRight class="size-4 text-muted" aria-hidden="true" />
      </RouterLink>
    </li>
  </ul>
</template>
